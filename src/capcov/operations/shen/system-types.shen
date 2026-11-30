(datatype caps-expr
  V : string;
  ______________________
  [literal V] : caps-expr;
  K : string;
  ______________________
  [argument K] : caps-expr;
  ______________________
  [row-key] : caps-expr;
  F : string;
  ______________________
  [row-field F] : caps-expr;
  T : string; K : caps-expr; F : string;
  ______________________
  [lookup T K F] : caps-expr;)

(datatype caps-pred
  ______________________
  [yes] : caps-pred;
  ______________________
  [no] : caps-pred;
  X : caps-expr; Y : caps-expr;
  ______________________
  [equal X Y] : caps-pred;
  P : caps-pred;
  ______________________
  [negate P] : caps-pred;
  P : caps-pred; Q : caps-pred;
  ______________________
  [both P Q] : caps-pred;
  P : caps-pred; Q : caps-pred;
  ______________________
  [either P Q] : caps-pred;
  T : string; K : caps-expr;
  ______________________
  [exists T K] : caps-pred;
  T : string; P : caps-pred;
  ______________________
  [some-row T P] : caps-pred;
  T : string; P : caps-pred;
  ______________________
  [every-row T P] : caps-pred;)

(datatype caps-field
  F : string; X : caps-expr;
  ______________________
  [F X] : caps-field;)

(datatype caps-action
  T : string; K : caps-expr; Fs : caps-fields;
  ______________________
  [insert T K Fs] : caps-action;
  T : string; K : caps-expr; F : string; V : caps-expr;
  ______________________
  [update T K F V] : caps-action;
  T : string; K : caps-expr;
  ______________________
  [remove T K] : caps-action;
  Kind : string; V : caps-expr;
  ______________________
  [publish Kind V] : caps-action;
  Label : string; P : caps-pred;
  ______________________
  [require Label P] : caps-action;
  P : caps-pred; As : caps-actions; Bs : caps-actions;
  ______________________
  [choose P As Bs] : caps-action;
  T : string; P : caps-pred; As : caps-actions;
  ______________________
  [for-each T P As] : caps-action;)

(datatype caps-named
  N : string; A : caps-action;
  ______________________
  [named N A] : caps-named;)

(datatype caps-foreign
  F : string; T : string;
  ______________________
  [foreign F T] : caps-foreign;)

(datatype caps-table
  T : string; Fs : caps-columns; Us : (list string); Fks : caps-foreigns;
  ______________________
  [table T Fs Us Fks] : caps-table;)

(datatype caps-command
  N : string; Args : (list string); Pre : caps-pred; As : caps-actions; Post : caps-pred;
  ______________________
  [command N Args Pre As Post] : caps-command;)

(datatype caps-invariant
  N : string; P : caps-pred;
  ______________________
  [N P] : caps-invariant;)

(datatype caps-system-shape
  N : string; Ts : caps-tables; Cs : caps-commands; Ps : caps-invariants;
  ______________________
  [system N Ts Cs Ps] : caps-system-shape;)

(datatype caps-fields
  ______________________
  [] : caps-fields;
  X : caps-field; Xs : caps-fields;
  ______________________
  (cons X Xs) : caps-fields;)

(datatype caps-actions
  ______________________
  [] : caps-actions;
  X : caps-named; Xs : caps-actions;
  ______________________
  (cons X Xs) : caps-actions;)

(datatype caps-foreigns
  ______________________
  [] : caps-foreigns;
  X : caps-foreign; Xs : caps-foreigns;
  ______________________
  (cons X Xs) : caps-foreigns;)

(datatype caps-tables
  ______________________
  [] : caps-tables;
  X : caps-table; Xs : caps-tables;
  ______________________
  (cons X Xs) : caps-tables;)

(datatype caps-commands
  ______________________
  [] : caps-commands;
  X : caps-command; Xs : caps-commands;
  ______________________
  (cons X Xs) : caps-commands;)

(datatype caps-invariants
  ______________________
  [] : caps-invariants;
  X : caps-invariant; Xs : caps-invariants;
  ______________________
  (cons X Xs) : caps-invariants;)

(datatype caps-system
  if (caps.scoped? (capop.value M))
  M : caps-system-shape;
  ______________________
  M : caps-system;)

(datatype caps-columns
  ______________________
  [] : caps-columns;
  X : caps-column; Xs : caps-columns;
  ______________________
  (cons X Xs) : caps-columns;)

(datatype caps-column
  F : string;
  ______________________
  F : caps-column;
  F : string;
  ______________________
  [column F [text]] : caps-column;
  F : string;
  ______________________
  [column F [int32]] : caps-column;
  Vs : (list string); F : string;
  ______________________
  [column F [enum Vs]] : caps-column;)

(datatype caps-expr-arithmetic
  X : caps-expr; Y : caps-expr;
  ______________________
  [int-add X Y] : caps-expr;
  X : caps-expr; Y : caps-expr;
  ______________________
  [int-sub X Y] : caps-expr;)

(datatype caps-pred-arithmetic
  X : caps-expr; Y : caps-expr;
  ______________________
  [less-than X Y] : caps-pred;)

(datatype caps-expr-state
  X : caps-expr;
  ______________________
  [before X] : caps-expr;
  T : string;
  ______________________
  [count-rows T] : caps-expr;
  T : string; F : string;
  ______________________
  [sum-field T F] : caps-expr;)

\\ R02 PR 1 (docs/ir-specification.md, sections 4.1, 4.2 and 7). Outcome of
\\ one invocation, in the capcov.faults alphabet. The v1 request outcomes
\\ committed / rejected / aborted / unknown reach it through the bridge
\\ (caps.bridge-outcome, system.shen).
(datatype caps-outcome
  ______________________
  [ok] : caps-outcome;
  R : caps-fail-reason;
  ______________________
  [fail R] : caps-outcome;
  ______________________
  [info] : caps-outcome;)

(datatype caps-fail-reason
  L : string;
  ______________________
  [rejected L] : caps-fail-reason;
  ______________________
  [aborted] : caps-fail-reason;)

\\ Effect records: intent id, attempt id, logical effect. The logical effects
\\ are v1's runtime effects (system.py, _effect_terms), now typed. Through the
\\ bridge a v1 effect L of invocation Inv is [effect Inv Inv/body L].
(datatype caps-effect
  I : string; A : string; L : caps-logical-effect;
  ______________________
  [effect I A L] : caps-effect;)

(datatype caps-logical-effect
  T : string; K : string; Fs : caps-values;
  ______________________
  [create T K Fs] : caps-logical-effect;
  T : string; K : string; F : string; V : string;
  ______________________
  [put T K F V] : caps-logical-effect;
  T : string; K : string;
  ______________________
  [delete T K] : caps-logical-effect;
  Kind : string; V : string;
  ______________________
  [emit Kind V] : caps-logical-effect;)

(datatype caps-value
  F : string; V : string;
  ______________________
  [F V] : caps-value;)

(datatype caps-values
  ______________________
  [] : caps-values;
  X : caps-value; Xs : caps-values;
  ______________________
  (cons X Xs) : caps-values;)

\\ A system that names its assumptions (strings, section 7). R-ASSUME is a
\\ side condition of caps.scoped? (system.shen).
(datatype caps-system-assuming
  N : string; As : (list string); Ts : caps-tables; Cs : caps-commands; Ps : caps-invariants;
  ______________________
  [system N As Ts Cs Ps] : caps-system-shape;)

\\ Replies (docs/replies-and-linked-models.md). A command may name what it
\\ returns to its caller: values, and records of selected rows.
(datatype caps-reply-part
  N : string; X : caps-expr;
  ______________________
  [reply-value N X] : caps-reply-part;
  N : string; T : string; P : caps-pred; Fs : caps-fields;
  ______________________
  [reply-rows N T P Fs] : caps-reply-part;)

(datatype caps-reply-parts
  ______________________
  [] : caps-reply-parts;
  X : caps-reply-part; Xs : caps-reply-parts;
  ______________________
  (cons X Xs) : caps-reply-parts;)

(datatype caps-command-replying
  N : string; Args : (list string); Pre : caps-pred; As : caps-actions; Post : caps-pred; Rs : caps-reply-parts;
  ______________________
  [command N Args Pre As Post [reply | Rs]] : caps-command;)
