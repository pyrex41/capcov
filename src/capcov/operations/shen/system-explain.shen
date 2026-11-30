\\ Why a system model was refused. Loaded only after caps.typechecks? returned
\\ false: it never admits anything. Every "is this part acceptable" question is
\\ put to the same Shen types (system-types.shen) and scope functions
\\ (system.shen) as admission; only the walk to the smallest refused part and
\\ the wording are here. A model it cannot locate a fault in yields [].

(define capx.list?
  [] -> true
  [_ | Xs] -> (capx.list? Xs)
  _ -> false)

(define capx.flat
  _ [] -> []
  F [X | Xs] -> (append (F X) (capx.flat F Xs)))

(define capx.quote
  S -> (cn (n->string 34) (cn S (n->string 34))))

\\ A part written the way a model writes it.
(define capx.render
  [] -> "[]"
  [X | Xs] -> (cn "[" (cn (capx.items [X | Xs]) "]"))
  S -> (capx.quote S) where (string? S)
  X -> (str X))

(define capx.items
  [X] -> (capx.render X)
  [X | Xs] -> (cn (capx.render X) (cn " " (capx.items Xs))) where (cons? Xs)
  X -> (capx.render X))

(define capx.say
  Where Why Part -> [(cn Where (cn ": " (cn Why (cn ": " (capx.render Part)))))])

(define capx.in
  Where Kind Name -> (cn Where (cn Kind (cn " " (capx.render Name)))))

(define capx.typed?
  X Type -> (not (= false (shen.typecheck (capop.syntax X) Type))))

\\ ---- shape --------------------------------------------------------------

(define capx.shape
  Where X Type Parts Why ->
    (if (capx.typed? X Type)
        []
        (let Inner (capx.flat (/. P (capx.shape-part Where P)) Parts)
          (if (= Inner []) (capx.say Where Why X) Inner))))

(define capx.shape-part
  Where [expr X] -> (capx.shape-expr Where X)
  Where [pred P] -> (capx.shape-pred Where P)
  Where [action A] -> (capx.shape-named Where A)
  Where [binding F] -> (capx.shape Where F caps-field (capx.binding-parts F) "expected [Field Expression]"))

(define capx.binding-parts
  [_ X] -> [[expr X]]
  _ -> [])

(define capx.expr-parts
  [lookup _ K _] -> [[expr K]]
  [int-add X Y] -> [[expr X] [expr Y]]
  [int-sub X Y] -> [[expr X] [expr Y]]
  [before X] -> [[expr X]]
  _ -> [])

(define capx.pred-parts
  [equal X Y] -> [[expr X] [expr Y]]
  [less-than X Y] -> [[expr X] [expr Y]]
  [negate P] -> [[pred P]]
  [both P Q] -> [[pred P] [pred Q]]
  [either P Q] -> [[pred P] [pred Q]]
  [exists _ K] -> [[expr K]]
  [some-row _ P] -> [[pred P]]
  [every-row _ P] -> [[pred P]]
  _ -> [])

(define capx.each
  Tag Xs -> (map (/. X [Tag X]) Xs) where (capx.list? Xs)
  _ _ -> [])

(define capx.action-parts
  [insert _ K Fs] -> [[expr K] | (capx.each binding Fs)]
  [update _ K _ V] -> [[expr K] [expr V]]
  [remove _ K] -> [[expr K]]
  [publish _ V] -> [[expr V]]
  [require _ P] -> [[pred P]]
  [choose P As Bs] -> [[pred P] | (append (capx.each action As) (capx.each action Bs))]
  [for-each _ P As] -> [[pred P] | (capx.each action As)]
  _ -> [])

(define capx.shape-expr
  Where X -> (capx.shape Where X caps-expr (capx.expr-parts X) "not an expression"))

(define capx.shape-pred
  Where P -> (capx.shape Where P caps-pred (capx.pred-parts P) "not a predicate"))

(define capx.shape-named
  Where [named N A] ->
    (if (capx.typed? [named N A] caps-named)
        []
        (let Here (capx.in (cn Where ", ") "action" N)
             Inner (capx.flat (/. P (capx.shape-part Here P)) (capx.action-parts A))
          (if (= Inner []) (capx.say Here "not an action" A) Inner)))
  Where A -> (capx.say Where "an action is written [named Name Action]" A))

(define capx.shape-column
  Where F -> (if (capx.typed? F caps-column)
                 []
                 (capx.say Where "a field is a name or [column Name [text|int32|enum Values]]" F)))

(define capx.shape-unique
  _ U -> [] where (string? U)
  Where U -> (capx.say Where "a unique entry is one field name" U))

(define capx.shape-foreign
  Where F -> (if (capx.typed? F caps-foreign)
                 []
                 (capx.say Where "a foreign key is written [foreign Field Table]" F)))

(define capx.shape-list
  Where What F Xs -> (capx.flat F Xs) where (capx.list? Xs)
  Where What _ Xs -> (capx.say Where (cn What " must be a list") Xs))

(define capx.shape-table
  [table N Fields Unique Foreign] ->
    (if (capx.typed? [table N Fields Unique Foreign] caps-table)
        []
        (let Where (capx.in "" "table" N)
             Inner (append (capx.shape-list Where "the fields" (/. F (capx.shape-column Where F)) Fields)
                    (append (capx.shape-list Where "the unique fields" (/. U (capx.shape-unique Where U)) Unique)
                            (capx.shape-list Where "the foreign keys" (/. F (capx.shape-foreign Where F)) Foreign)))
          (if (= Inner []) (capx.say Where "not a table" N) Inner)))
  T -> (capx.say "tables" "a table is written [table Name Fields Unique Foreign]" T))

(define capx.shape-argument
  _ A -> [] where (string? A)
  Where A -> (capx.say Where "an argument name must be a string" A))

(define capx.shape-reply
  Where R ->
    (if (capx.typed? R caps-reply-part)
        []
        (let Inner (capx.flat (/. P (capx.shape-part Where P)) (capx.reply-parts R))
          (if (= Inner [])
              (capx.say Where "a reply part is [reply-value Name Expr] or [reply-rows Name Table Pred Fields]" R)
              Inner))))

(define capx.reply-parts
  [reply-value _ X] -> [[expr X]]
  [reply-rows _ _ P Fs] -> [[pred P] | (capx.each binding Fs)]
  _ -> [])

(define capx.shape-body
  Where Args Pre As Post Replies ->
    (append (capx.shape-list Where "the arguments" (/. A (capx.shape-argument Where A)) Args)
     (append (capx.shape-pred (cn Where ", precondition") Pre)
      (append (capx.shape-list Where "the actions" (/. A (capx.shape-named Where A)) As)
       (append (capx.shape-pred (cn Where ", postcondition") Post)
               (capx.flat (/. R (capx.shape-reply (cn Where ", reply") R)) Replies))))))

(define capx.shape-command
  [command N Args Pre As Post] ->
    (capx.command-fault [command N Args Pre As Post] (capx.in "" "command" N)
                        (/. W (capx.shape-body W Args Pre As Post [])))
  [command N Args Pre As Post [reply | Rs]] ->
    (capx.command-fault [command N Args Pre As Post [reply | Rs]] (capx.in "" "command" N)
                        (/. W (capx.shape-body W Args Pre As Post Rs))) where (capx.list? Rs)
  C -> (capx.say "commands" "a command is [command Name Args Pre Actions Post] with an optional [reply ...]" C))

(define capx.command-fault
  C Where Body ->
    (if (capx.typed? C caps-command)
        []
        (let Inner (Body Where)
          (if (= Inner []) (capx.say Where "not a command" (nth 2 C)) Inner))))

(define capx.shape-invariant
  [N P] -> (if (capx.typed? [N P] caps-invariant)
               []
               (let Where (capx.in "" "invariant" N)
                    Inner (capx.shape-pred Where P)
                 (if (= Inner []) (capx.say Where "an invariant name must be a string" N) Inner)))
  I -> (capx.say "invariants" "an invariant is written [Name Predicate]" I))

\\ ---- scope --------------------------------------------------------------

(define capx.repeated
  [] -> []
  [X | Xs] -> (if (element? X Xs) [X | (capx.repeated (remove X Xs))] (capx.repeated Xs)))

(define capx.duplicates
  Where What Names -> (capx.flat (/. N (capx.say Where (cn "duplicate " What) N)) (capx.repeated Names)))

(define capx.limit
  Where What Max Xs -> (if (> (length Xs) Max) (capx.say Where (cn "too many " What) (length Xs)) []))

(define capx.scope-expr
  Where X Args Row Ts ->
    (if (caps.scope-expr? X Args Row Ts) [] (capx.expr-fault Where X Args Row Ts)))

(define capx.expr-fault
  Where [argument K] _ _ _ -> (capx.say Where "undeclared argument" K)
  Where [row-key] _ _ _ -> (capx.say Where "there is no current row here" [row-key])
  Where [row-field F] _ no-row _ -> (capx.say Where "there is no current row here" [row-field F])
  Where [row-field F] _ Row _ -> (capx.say Where (cn "table " (cn (capx.render Row) " has no field")) F)
  Where [before X] Args Row Ts ->
    (if (element? caps.before Args)
        (capx.scope-expr Where X Args Row Ts)
        (capx.say Where "before is only allowed in a postcondition or reply" [before X]))
  Where [count-rows T] _ _ _ -> (capx.say Where "unknown table" T)
  Where [sum-field T F] _ _ _ -> (capx.say Where "unknown table or field" [sum-field T F])
  Where [lookup T K F] Args Row Ts ->
    (if (caps.member-field? T F Ts)
        (capx.scope-expr Where K Args Row Ts)
        (capx.say Where "unknown table or field" [lookup T F]))
  Where [int-add X Y] Args Row Ts ->
    (append (capx.scope-expr Where X Args Row Ts) (capx.scope-expr Where Y Args Row Ts))
  Where [int-sub X Y] Args Row Ts ->
    (append (capx.scope-expr Where X Args Row Ts) (capx.scope-expr Where Y Args Row Ts))
  _ _ _ _ _ -> [])

(define capx.scope-pred
  Where P Args Row Ts ->
    (if (caps.scope-pred? P Args Row Ts) [] (capx.pred-fault Where P Args Row Ts)))

(define capx.pred-fault
  Where [equal X Y] Args Row Ts ->
    (append (capx.scope-expr Where X Args Row Ts) (capx.scope-expr Where Y Args Row Ts))
  Where [less-than X Y] Args Row Ts ->
    (append (capx.scope-expr Where X Args Row Ts) (capx.scope-expr Where Y Args Row Ts))
  Where [negate P] Args Row Ts -> (capx.scope-pred Where P Args Row Ts)
  Where [both P Q] Args Row Ts ->
    (append (capx.scope-pred Where P Args Row Ts) (capx.scope-pred Where Q Args Row Ts))
  Where [either P Q] Args Row Ts ->
    (append (capx.scope-pred Where P Args Row Ts) (capx.scope-pred Where Q Args Row Ts))
  Where [exists T K] Args Row Ts ->
    (if (caps.member-table? T Ts)
        (capx.scope-expr Where K Args Row Ts)
        (capx.say Where "unknown table" T))
  Where [some-row T P] Args _ Ts ->
    (if (caps.member-table? T Ts)
        (capx.scope-pred Where P Args T Ts)
        (capx.say Where "unknown table" T))
  Where [every-row T P] Args _ Ts ->
    (if (caps.member-table? T Ts)
        (capx.scope-pred Where P Args T Ts)
        (capx.say Where "unknown table" T))
  _ _ _ _ _ -> [])

(define capx.scope-named
  Where [named N A] Args Row Ts ->
    (if (caps.scope-action? A Args Row Ts)
        []
        (capx.action-fault (capx.in (cn Where ", ") "action" N) A Args Row Ts)))

(define capx.scope-actions
  Where As Args Row Ts -> (capx.flat (/. A (capx.scope-named Where A Args Row Ts)) As))

(define capx.action-fault
  Where [insert T K Fs] Args Row Ts ->
    (if (caps.member-table? T Ts)
        (append (capx.scope-expr Where K Args Row Ts)
         (append (if (= (caps.sorted (map (function hd) Fs))
                        (caps.sorted (caps.field-names (nth 3 (caps.table T Ts)))))
                     []
                     (capx.say Where "an insert sets exactly the table's fields, each once"
                               (map (function hd) Fs)))
                 (capx.flat (/. F (capx.scope-expr Where (nth 2 F) Args Row Ts)) Fs)))
        (capx.say Where "unknown table" T))
  Where [update T K F V] Args Row Ts ->
    (if (caps.member-field? T F Ts)
        (append (capx.scope-expr Where K Args Row Ts) (capx.scope-expr Where V Args Row Ts))
        (capx.say Where "unknown table or field" [update T F]))
  Where [remove T K] Args Row Ts ->
    (if (caps.member-table? T Ts)
        (capx.scope-expr Where K Args Row Ts)
        (capx.say Where "unknown table" T))
  Where [publish _ V] Args Row Ts -> (capx.scope-expr Where V Args Row Ts)
  Where [require _ P] Args Row Ts -> (capx.scope-pred Where P Args Row Ts)
  Where [choose P As Bs] Args Row Ts ->
    (append (capx.scope-pred Where P Args Row Ts)
            (append (capx.scope-actions Where As Args Row Ts) (capx.scope-actions Where Bs Args Row Ts)))
  Where [for-each T P As] Args _ Ts ->
    (if (caps.member-table? T Ts)
        (append (capx.scope-pred Where P Args T Ts) (capx.scope-actions Where As Args T Ts))
        (capx.say Where "unknown table" T))
  _ _ _ _ _ -> [])

(define capx.stale
  Where true Part -> (capx.say Where "a reply cannot use a row field under before" Part)
  _ false _ -> [])

(define capx.scope-reply
  Where [reply-value N X] Args Ts ->
    (capx.scope-expr (capx.in (cn Where ", ") "reply" N) X [caps.before | Args] no-row Ts)
  Where [reply-rows N T P Fs] Args Ts ->
    (let Here (capx.in (cn Where ", ") "reply" N)
         Inside [caps.before | Args]
      (if (caps.member-table? T Ts)
          (append (capx.limit Here "fields" 64 Fs)
           (append (capx.duplicates Here "field" (map (function hd) Fs))
            (append (capx.stale Here (caps.stale-pred? P) P)
             (append (capx.scope-pred Here P Inside T Ts)
              (capx.flat (/. F (append (capx.stale Here (caps.stale-expr? (nth 2 F)) (nth 2 F))
                                       (capx.scope-expr Here (nth 2 F) Inside T Ts)))
                         Fs)))))
          (capx.say Here "unknown table" T))))

(define capx.scope-body
  Where Args Pre As Post Ts ->
    (append (capx.duplicates Where "argument" Args)
     (append (capx.duplicates Where "action name" (caps.names As))
      (append (capx.limit Where "named actions" 64 (caps.names As))
       (append (capx.scope-pred (cn Where ", precondition") Pre Args no-row Ts)
        (append (capx.scope-actions Where As Args no-row Ts)
                (capx.scope-pred (cn Where ", postcondition") Post [caps.before | Args] no-row Ts)))))))

(define capx.scope-command
  [command N Args Pre As Post] Ts -> (capx.scope-body (capx.in "" "command" N) Args Pre As Post Ts)
  [command N Args Pre As Post [reply | Rs]] Ts ->
    (let Where (capx.in "" "command" N)
      (append (capx.scope-body Where Args Pre As Post Ts)
       (append (capx.limit Where "reply parts" 16 Rs)
        (append (capx.duplicates Where "reply name" (caps.reply-names Rs))
                (capx.flat (/. R (capx.scope-reply Where R Args Ts)) Rs))))))

(define capx.foreign-fault
  Where [foreign F T] Fields Ts ->
    (append (if (element? F Fields) [] (capx.say Where "a foreign key names an unknown field" F))
            (if (caps.member-table? T Ts) [] (capx.say Where "a foreign key names an unknown table" T))))

(define capx.scope-table
  [table N Columns Unique Foreign] Ts ->
    (let Where (capx.in "" "table" N)
         Fields (caps.field-names Columns)
      (append (capx.duplicates Where "field" Fields)
       (append (capx.duplicates Where "unique field" Unique)
        (append (capx.limit Where "fields" 64 Columns)
         (append (capx.flat (/. U (if (element? U Fields) [] (capx.say Where "unknown unique field" U))) Unique)
                 (capx.flat (/. F (capx.foreign-fault Where F Fields Ts)) Foreign)))))))

\\ ---- whole model --------------------------------------------------------

(define capx.shapes
  N Ts Cs Ps ->
    (append (if (string? N) [] (capx.say "system" "the name must be a string" N))
     (append (capx.shape-list "system" "the tables" (/. T (capx.shape-table T)) Ts)
      (append (capx.shape-list "system" "the commands" (/. C (capx.shape-command C)) Cs)
              (capx.shape-list "system" "the invariants" (/. P (capx.shape-invariant P)) Ps)))))

(define capx.scopes
  Ts Cs Ps ->
    (append (capx.limit "system" "tables" 64 Ts)
     (append (capx.limit "system" "commands" 512 Cs)
      (append (capx.duplicates "system" "table" (map (/. T (nth 2 T)) Ts))
       (append (capx.duplicates "system" "command" (map (/. C (nth 2 C)) Cs))
        (append (capx.duplicates "system" "invariant" (map (function hd) Ps))
         (append (capx.flat (/. T (capx.scope-table T Ts)) Ts)
          (append (capx.flat (/. C (capx.scope-command C Ts)) Cs)
                  (capx.flat (/. P (capx.scope-pred (capx.in "" "invariant" (hd P)) (nth 2 P) [] no-row Ts))
                             Ps)))))))))

\\ Scope questions assume well-shaped parts, so shape faults are reported alone.
(define capx.model
  N Ts Cs Ps ->
    (let Shape (capx.shapes N Ts Cs Ps)
      (if (= Shape []) (capx.scopes Ts Cs Ps) Shape)))

(define caps.explain
  [system N As Ts Cs Ps] ->
    (let Found (capx.model N Ts Cs Ps)
      (if (and (= Found []) (not (caps.assumptions-ok? As Cs)))
          (capx.say "system" "assumptions must be distinct known names that cover the commands" As)
          Found))
  [system N Ts Cs Ps] -> (capx.model N Ts Cs Ps)
  M -> (capx.say "model" "expected [system Name Tables Commands Invariants]" M))
