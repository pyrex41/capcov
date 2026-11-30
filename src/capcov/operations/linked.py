"""Interface queries and linked caller/callee histories.

docs/replies-and-linked-models.md, sections 2 and 3. Every judgment about a
single case is Shen's (evaluate, recheck). This module only relates cases: the
rules below are host code over rechecked results.
"""

from __future__ import annotations

import copy

from capcov.claims.spec.parser import parse, Symbol

from . import OperationError, _sha
from .native import invoke
from .system import (
    ADMITTED,
    SYSTEM_LIBRARIES,
    _refusal,
    _term,
    digest,
    evaluate,
    recheck,
    wire_state,
)

ARMS = ("ok", "rejected", "aborted", "info")
V1_ARM = {
    "committed": "ok",
    "rejected": "rejected",
    "aborted": "aborted",
    "unknown": "info",
}


def _requires_precondition_label(source):
    pending = list(parse(source, "<system>"))
    while pending:
        value = pending.pop().value
        if not isinstance(value, tuple):
            continue
        if (
            len(value) == 3
            and isinstance(value[0].value, Symbol)
            and value[0].value.text == "require"
            and value[1].value == "precondition"
        ):
            return True
        pending.extend(value)
    return False


def allowed(source, state, calls, *, fuel=1024, timeout=60):
    """Which candidate calls the model allows in a state: precondition holds.

    A call a later requirement rejects is still allowed. A call whose
    evaluation raises a model error is unresolved, neither.
    """
    _term(source)
    if _requires_precondition_label(source):
        raise OperationError(
            'a require labelled "precondition" cannot be told from a precondition'
        )
    if not isinstance(calls, list) or any(
        not isinstance(c, dict) or set(c) != {"command", "args"} for c in calls
    ):
        raise OperationError("candidate calls require command and args")
    evaluation = evaluate(
        source,
        [dict(c, state=state, outcome="committed") for c in calls],
        fuel=fuel,
        timeout=timeout,
        case_errors=True,
    )
    report = {
        "format": "capcov-system-allowed-v1",
        "model": evaluation["model"],
        "state": digest(state),
        "allowed": [],
        "refused": [],
        "unresolved": [],
    }
    for call, result in zip(calls, evaluation["results"]):
        if "error" in result:
            report["unresolved"].append(dict(call, error=result["error"]))
        else:
            refused = result["transition"] == ["rejected", "precondition"]
            report["refused" if refused else "allowed"].append(copy.deepcopy(call))
    return report


def _name(value):
    return isinstance(value, str) and bool(value)


def _source(value, kinds):
    """One declared value: exactly one of the permitted kinds."""
    if not isinstance(value, dict) or len(value) != 1:
        return False
    ((kind, what),) = value.items()
    return kind in kinds and (what is True if kind == "label" else isinstance(what, str))


def _link(link):
    def refuse(why):
        raise OperationError("invalid link declaration: " + why)

    if (
        not isinstance(link, dict)
        or set(link) != {"format", "requests"}
        or link["format"] != "capcov-link-v1"
        or not isinstance(link["requests"], list)
        or not link["requests"]
    ):
        refuse("requires format capcov-link-v1 and requests")
    emits, commands, responses = {}, {}, {}
    for entry in link["requests"]:
        if not isinstance(entry, dict) or set(entry) != {
            "emit",
            "command",
            "key",
            "args",
            "responses",
        }:
            refuse("a request takes emit, command, key, args and responses")
        if not all(_name(entry[k]) for k in ("emit", "command", "key")):
            refuse("emit, command and key are names")
        if entry["emit"] in emits or entry["command"] in commands:
            refuse("each emit and each command is linked once")
        if (
            not isinstance(entry["args"], dict)
            or entry["key"] in entry["args"]
            or not all(_source(v, ("argument", "literal")) for v in entry["args"].values())
        ):
            refuse("args map each other callee argument to an argument or literal")
        emits[entry["emit"]] = commands[entry["command"]] = entry
        arms = entry["responses"]
        if not isinstance(arms, dict) or set(arms) != set(ARMS):
            refuse("responses require exactly " + ", ".join(ARMS))
        for arm, response in arms.items():
            if (
                not isinstance(response, dict)
                or set(response) != {"command", "key", "args"}
                or not _name(response["command"])
                or not _name(response["key"])
                or not isinstance(response["args"], dict)
                or response["key"] in response["args"]
            ):
                refuse("a response takes command, key and args")
            kinds = {"ok": ("reply",), "rejected": ("label",)}.get(arm, ())
            if not all(_source(v, kinds) for v in response["args"].values()):
                refuse(f"the {arm} response cannot carry that value")
            if response["command"] in responses:
                refuse("each response command is used by one arm")
            responses[response["command"]] = (entry, arm, response)
    return emits, commands, responses


def _data(node):
    value = node.value
    if isinstance(value, tuple):
        return [_data(n) for n in value]
    return value.text if isinstance(value, Symbol) else value


def _signatures(source):
    """Per command: its arguments, published kinds and reply value names."""
    system = _data(parse(source, "<system>")[0])
    signatures = {}
    for command in system[-2]:
        kinds, pending = set(), [command[4]]
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                if len(node) == 3 and node[0] == "publish":
                    kinds.add(node[1])
                pending.extend(node)
        reply = command[6][1:] if len(command) == 7 else []
        signatures[command[1]] = {
            "args": set(command[2]),
            "emits": kinds,
            "values": {p[1] for p in reply if p[0] == "reply-value"},
        }
    return signatures


def _typecheck(source, timeout):
    """Shen's construction judgment, for a side that may have no case to run."""
    valid, _ = invoke(
        f"(let M {_term(source)} [{ADMITTED}])",
        SYSTEM_LIBRARIES,
        timeout=timeout,
    )
    if valid != [True]:
        raise OperationError(_refusal(source, timeout))


def _against_models(emits, caller, callee):
    """A declaration naming what a model lacks would read as a bad history."""

    def refuse(why):
        raise OperationError("invalid link declaration: " + why)

    for kind, entry in emits.items():
        publishers = [c for c in caller.values() if kind in c["emits"]]
        if not publishers:
            refuse(f"no caller command publishes {kind!r}")
        command = callee.get(entry["command"])
        if command is None or command["args"] != {entry["key"], *entry["args"]}:
            refuse(f"callee command {entry['command']!r} must take exactly the key and args")
        for value in entry["args"].values():
            if "argument" in value and any(
                value["argument"] not in c["args"] for c in publishers
            ):
                refuse(f"a command publishing {kind!r} lacks argument {value['argument']!r}")
        for response in entry["responses"].values():
            taker = caller.get(response["command"])
            if taker is None or taker["args"] != {response["key"], *response["args"]}:
                refuse(
                    f"caller command {response['command']!r} must take exactly the key and args"
                )
            for value in response["args"].values():
                if "reply" in value and value["reply"] not in command["values"]:
                    refuse(f"{entry['command']!r} has no reply value {value['reply']!r}")


def _arm(outcome):
    if isinstance(outcome, str):
        return V1_ARM[outcome]
    if outcome[0] == "fail":
        return outcome[1][0]
    return outcome[0]


def check_link(
    caller_source,
    callee_source,
    link,
    caller,
    callee,
    order,
    *,
    timeout=60,
):
    """Relate one sequential caller history to the callee history it caused.

    caller and callee are certificates, or None for a side with no observed
    case; order lists every case of both exactly
    once as [side, index], in the order they happened. The order is the
    recorder's claim: nothing here establishes it. Returns verdict matches,
    mismatch or unresolved, mismatch dominating.
    """
    emits, commands, responses = _link(link)
    certificates = {}
    for side, source, certificate in (
        ("caller", caller_source, caller),
        ("callee", callee_source, callee),
    ):
        if certificate is None:
            _typecheck(source, timeout)
            certificate = {"requests": [], "evaluation": {"results": []}, "sha256": None}
        else:
            recheck(source, certificate, timeout=timeout)
        certificates[side] = certificate
    _against_models(emits, _signatures(caller_source), _signatures(callee_source))
    expected = [
        [side, i]
        for side, certificate in certificates.items()
        for i in range(len(certificate["requests"]))
    ]
    if (
        not isinstance(order, list)
        or any(
            not isinstance(e, list) or len(e) != 2 or type(e[1]) is not int
            for e in order
        )
        or sorted(map(repr, order)) != sorted(map(repr, expected))
    ):
        raise OperationError("order must list every case of both sides exactly once")
    mismatches, unresolved = [], []
    last = {"caller": -1, "callee": -1}
    states = {}
    asked = {}  # (command, key) -> emits, each with the emitting case's arguments
    invoked = {}  # (command, key) -> invocations
    # The order and each side's first state are the recorder's claim.
    assumptions = ["sequential-history-v1", "declared-initial-state-v1"]
    initial = {"caller": None, "callee": None}
    unseen_requests = False  # a caller case whose effects were not observed
    gap = -1  # the last event after which something may have happened unseen
    unjudged = {}  # (command, key) -> last response case that could not count

    for event, (side, index) in enumerate(order):
        if index <= last[side]:
            raise OperationError("order must keep each side's certificate order")
        last[side] = index

        def found(into, why):
            into.append({"event": event, "side": side, "case": index, "reason": why})

        request = certificates[side]["requests"][index]
        result = certificates[side]["evaluation"]["results"][index]
        for name in result.get("assumptions", []):
            if name not in assumptions:
                assumptions.append(name)
        observed = request.get("observed")
        if side not in states:
            initial[side] = digest(request["state"])
        if side in states and (
            states[side] is None or wire_state(request["state"]) != states[side]
        ):
            found(unresolved, "state does not continue from the previous case")
            gap = event
        states[side] = None if observed is None else wire_state(observed["state"])
        command, args = request["command"], request["args"]
        judged = None
        if observed is None or "error" in result:
            judged = (unresolved, "no observation to judge")
        elif result["observed_matches"] is not True or result["trace_valid"] is False:
            judged = (mismatches, "observation is not admitted by the model")
        if judged:
            found(*judged)
            # What an unjudged case did is unknown, which is not "nothing": it
            # must not turn a later truthful step into a mismatch.
            if side == "caller":
                unseen_requests = True
                gap = event
                if command in responses:
                    entry, _, response = responses[command]
                    unjudged[(entry["command"], args.get(response["key"]))] = event
            elif command in commands:
                key = (command, args.get(commands[command]["key"]))
                invoked.setdefault(key, []).append(
                    {
                        "args": args,
                        "arm": "info",
                        "changed": None,
                        "label": None,
                        "reply": None,
                        "answered": False,
                        "told": False,
                        "event": event,
                    }
                )
            continue
        effects = [e[3] if e[0] == "effect" else e for e in observed["effects"]]
        moved = bool(effects) or wire_state(request["state"]) != states[side]

        if side == "callee":
            entry = commands.get(command)
            if entry is None:
                found(mismatches, "invocation of a command no link names")
                continue
            key = (command, args.get(entry["key"]))
            if key not in asked:
                found(
                    unresolved if unseen_requests else mismatches,
                    "invocation no earlier caller request accounts for",
                )
                continue
            emit = asked[key][-1]
            wanted = {entry["key"]: key[1]}
            for name, value in entry["args"].items():
                wanted[name] = value.get("literal", emit["args"].get(value.get("argument")))
            if args != wanted:
                found(mismatches, "invocation arguments differ from the request")
            earlier = invoked.setdefault(key, [])
            if earlier and earlier[0]["args"] != args:
                found(mismatches, "a retry changed the request")
            if moved and any(i["changed"] for i in earlier):
                found(mismatches, "duplicate commit for one request")
            arm = _arm(request["outcome"])
            earlier.append(
                {
                    "args": args,
                    "arm": arm,
                    "changed": moved,
                    "label": result["transition"][1] if arm == "rejected" else None,
                    "reply": observed.get("reply"),
                    "answered": False,
                    "told": False,
                    "event": event,
                }
            )
            emit["invoked"] = True
            continue

        arm_run = _arm(request["outcome"])
        # A response is taken in only if the caller's observation shows it ran:
        # a refused or aborted one told the caller nothing, and an unknown one
        # counts only when it visibly changed something.
        taken = arm_run == "ok" or (arm_run == "info" and moved)
        if command in responses and taken:
            entry, arm, response = responses[command]
            key = (entry["command"], args.get(response["key"]))
            attempts = invoked.get(key, [])
            latest = attempts[-1] if attempts else None
            if key not in asked:
                found(
                    unresolved if unseen_requests else mismatches,
                    "response to a request never made",
                )
                continue
            if arm != "info":
                denies = arm in ("rejected", "aborted")
                # The request may have been made again, and served, unseen: only
                # a request and an invocation both seen since the last gap can
                # contradict what the caller was told.
                doubt = latest is not None and (
                    min(asked[key][-1]["event"], latest["event"]) < gap
                )
                against = unresolved if doubt else mismatches
                if denies and any(i["changed"] for i in attempts):
                    found(mismatches, "response denies an earlier commit")
                elif denies and any(i["changed"] is None for i in attempts):
                    found(unresolved, "an earlier attempt may have committed")
                elif not asked[key][-1]["invoked"] or latest is None:
                    found(unresolved, "definite response with no observed invocation")
                elif latest["arm"] == "info":
                    found(unresolved, "definite response to an unobserved outcome")
                elif latest["arm"] != arm:
                    found(against, "response arm differs from what happened")
                else:
                    if latest["told"]:
                        found(against, "a second response to one invocation")
                    latest["told"] = True
                    wanted = {response["key"]: key[1]}
                    values = {
                        part[1]: part[2]
                        for part in latest["reply"] or []
                        if part[0] == "reply-value"
                    }
                    for name, value in response["args"].items():
                        wanted[name] = (
                            latest["label"]
                            if "label" in value
                            else values.get(value["reply"])
                        )
                    if args != wanted:
                        found(against, "response values differ from the invocation")
            if latest is not None:
                latest["answered"] = True
        for effect in effects:
            if effect[0] != "emit":
                continue
            entry = emits.get(effect[1])
            if entry is None:
                found(mismatches, "caller effect no link names")
                continue
            asked.setdefault((entry["command"], effect[2]), []).append(
                {"args": args, "invoked": False, "event": event}
            )

    for (command, key), requests in asked.items():
        for emit in requests:
            if not emit["invoked"]:
                unresolved.append(
                    {
                        "event": emit["event"],
                        "reason": "request has no observed invocation",
                        "command": command,
                        "key": key,
                    }
                )
    for (command, key), invocations in invoked.items():
        # A later invocation's response answers the transport's earlier tries.
        if not invocations[-1]["answered"]:
            finding = {
                "event": invocations[-1]["event"],
                "reason": "invocation has no observed response",
                "command": command,
                "key": key,
            }
            # Not a second fault: a response ran but its own case did not count.
            later = unjudged.get((command, key), -1)
            if later > finding["event"]:
                finding["unaccepted_response_event"] = later
            unresolved.append(finding)
    if not order:
        unresolved.append({"event": None, "reason": "empty history"})
    report = {
        "format": "capcov-link-report-v1",
        "verdict": "mismatch"
        if mismatches
        else "unresolved"
        if unresolved
        else "matches",
        "mismatches": mismatches,
        "unresolved": unresolved,
        "assumptions": assumptions,
        "initial": initial,
        "link": digest(link),
        **{
            side: {
                "model": _sha(source.encode()),
                "certificate": certificates[side]["sha256"],
            }
            for side, source in (("caller", caller_source), ("callee", callee_source))
        },
        "order": digest(order),
    }
    report["sha256"] = digest(report)
    return report
