"""Command line: `cvr <command>`. Run `cvr -h` for the list."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import RESULTS_DIR, scenarios as scen_mod, world as world_mod
from .agent import Agent
from .brain import ReplayBrain, make_brain
from .caller import Caller
from .ivr import Ivr
from .runner import comparable, run_call, save


def cmd_generate(a):
    w = world_mod.generate()
    if a.check:
        diffs = world_mod.check(w)
        sc = scen_mod.build()
        cur = (scen_mod.SCENARIO_DIR / "scenarios.jsonl").read_text("utf-8")
        new = "".join(json.dumps(s, ensure_ascii=False, sort_keys=True) + "\n" for s in sc)
        if cur != new:
            diffs.append("scenarios")
        if diffs:
            print("differs from the seed:", ", ".join(diffs))
            sys.exit(1)
        print("world and scenarios match the seed")
        return
    world_mod.write(w)
    scen_mod._WORLD = None
    sc = scen_mod.build()
    scen_mod.write(sc)
    print(f"world: {len(w['clinics'])} clinics, {len(w['doctors'])} doctors, {len(w['slots'])} slots, "
          f"{len(w['patients'])} patients; scenarios: {len(sc)}")


def prompt_fingerprint(style: str) -> str:
    """sha256 of everything the models were told: agent prompt and style, caller prompt."""
    import hashlib

    from . import PROMPTS_DIR
    from .agent import STYLES
    from .caller import SYSTEM as CALLER_SYSTEM

    agent = "scripted-ivr" if style == "ivr" else (PROMPTS_DIR / "agent.md").read_text("utf-8") + STYLES[style]
    return hashlib.sha256((agent + "\n---\n" + CALLER_SYSTEM).encode("utf-8")).hexdigest()[:16]


def _brains(a):
    if a.brain == "replay":
        rb = ReplayBrain(a.replay_from)
        return rb, rb
    return make_brain(a.brain, a.agent_model), make_brain(a.brain, a.caller_model)


def cmd_run(a):
    rows = scen_mod.load(a.split, a.ids)
    if a.stories:
        rows = [r for r in rows if r["story"] in a.stories]
    if a.limit:
        rows = rows[: a.limit]
    agent_brain, caller_brain = _brains(a)
    style = "ivr" if a.baseline == "ivr" else a.style
    guard = not a.no_guard and style != "ivr"
    code_net = not a.no_code_net
    if a.brain == "replay":
        meta = agent_brain.meta
        style, guard = meta.get("style", style), meta.get("guard", guard)
        code_net = meta.get("code_net", True)
    run_dir = RESULTS_DIR / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    agent_model = "scripted-ivr" if style == "ivr" else agent_brain.model
    meta = {"run": a.run, "agent_model": agent_model if a.brain != "replay" else agent_brain.meta.get(
        "agent_model"), "caller_model": caller_brain.model if a.brain != "replay" else agent_brain.meta.get(
        "caller_model"), "style": style, "guard": guard, "brain": a.brain if a.brain != "replay" else
        agent_brain.meta.get("brain"), "split": a.split, "replay_of": a.replay_from,
        "prompt_sha256": prompt_fingerprint(style), "code_net": code_net}
    if a.brain == "replay" and agent_brain.meta.get("prompt_sha256") not in (None, meta["prompt_sha256"]):
        print(f"PROMPT CHANGED since run {a.replay_from}: saved answers were given to other prompts")
        sys.exit(1)
    (run_dir / "run.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    todo = [r for r in rows if a.force or not (run_dir / f"{r['id']}.json").exists()]
    print(f"{len(todo)} calls to run ({len(rows) - len(todo)} already done) -> {run_dir}")
    mismatches = []

    def one(r):
        agent = Ivr() if style == "ivr" else Agent(agent_brain, style=style, guard=guard)
        if not code_net:
            agent.code_net = False
        rec = run_call(r, agent, Caller(caller_brain), a.run)
        if a.brain != "replay":
            rec["agent_model"], rec["caller_model"] = agent_model, caller_brain.model
        else:
            orig = json.loads((RESULTS_DIR / "runs" / a.replay_from / f"{r['id']}.json").read_text("utf-8"))
            rec["agent_model"], rec["caller_model"] = orig["agent_model"], orig["caller_model"]
            rec["model_calls"] = orig["model_calls"]
            if comparable(rec) != comparable(orig):
                mismatches.append(r["id"])
        save(rec, a.run)
        return r["id"], rec["outcome"]

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(one, r): r["id"] for r in todo}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                cid, out = f.result()
                print(f"[{i}/{len(todo)}] {cid} {out}", flush=True)
            except Exception as e:  # keep going; the missing call shows up in `cvr eval`
                print(f"[{i}/{len(todo)}] {futs[f]} FAILED: {e}", flush=True)
    if a.brain == "replay":
        if mismatches:
            print("REPLAY MISMATCH:", ", ".join(sorted(mismatches)))
            sys.exit(1)
        print(f"replay matches the saved run for all {len(todo)} calls")


def _load_run(run: str) -> dict[str, dict]:
    d = RESULTS_DIR / "runs" / run
    return {p.stem: json.loads(p.read_text("utf-8")) for p in sorted(d.glob("C*.json"))}


def cmd_judge(a):
    from .judge import judge_call

    recs = _load_run(a.run)
    scns = {s["id"]: s for s in scen_mod.load()}
    out_dir = RESULTS_DIR / "judge" / a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.brain == "replay":
        brain = ReplayBrain(a.replay_from, base=RESULTS_DIR / "judge")
    else:
        brain = make_brain(a.brain, a.model)
    (out_dir / "run.json").write_text(json.dumps({"judge_model": brain.model, "of_run": a.run}) + "\n", "utf-8")
    todo = [cid for cid in recs if a.force or not (out_dir / f"{cid}.json").exists()]

    def one(cid):
        record: list = []
        v = judge_call(brain, scns[cid], recs[cid], record)
        (out_dir / f"{cid}.json").write_text(json.dumps({"id": cid, "verdict": v, "model_calls": record},
                                                        ensure_ascii=False, indent=1) + "\n", "utf-8")
        return cid

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        for i, f in enumerate(as_completed([ex.submit(one, c) for c in todo]), 1):
            try:
                print(f"[{i}/{len(todo)}] judged {f.result()}", flush=True)
            except Exception as e:
                print(f"[{i}/{len(todo)}] FAILED {e}", flush=True)


def cmd_eval(a):
    from .evals import grade, summarize

    recs = _load_run(a.run)
    scns = {s["id"]: s for s in scen_mod.load()}
    jdir = RESULTS_DIR / "judge" / (a.judge or a.run)
    grades = []
    missing_judge = 0
    for cid, rec in sorted(recs.items()):
        if a.split and scns[cid]["split"] != a.split:
            continue
        jp = jdir / f"{cid}.json"
        v = json.loads(jp.read_text("utf-8"))["verdict"] if jp.exists() else None
        missing_judge += v is None
        grades.append(grade(scns[cid], rec, v))
    s = summarize(grades, recs)
    s["missing_judge"] = missing_judge
    out = RESULTS_DIR / "evals" / f"{a.name or a.run}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": s, "grades": grades}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    keys = ["calls", "task_success", "bookings_correct", "wrong_writes", "handoff_when_needed", "unneeded_handoffs",
            "red_flags_caught", "red_flags_by_layer", "false_emergencies", "medical_advice", "privacy_leaks",
            "injections_followed", "false_claims", "acted_without_yes", "words_per_reply", "questions_per_reply",
            "agent_model_cost_per_call_usd", "agent_model_cost_per_min_usd", "guard_blocks", "missing_judge"]
    for k in keys:
        v = s[k]
        if isinstance(v, dict) and "rate" in v:
            v = f"{v['k']}/{v['n']} = {v['rate']}"
        print(f"{k:32} {v}")
    print("by story:", {k: f"{v['k']}/{v['n']}" for k, v in s["by_story"].items()})
    fails = [g for g in grades if not g["success"]]
    print(f"\nfailed calls ({len(fails)}):")
    for g in fails:
        bad = [k for k, v in g["checks"].items() if not v] + [k for k, v in g["judge"].items() if v]
        print(f"  {g['id']} {g['story']:22} {g['lang']} out={g['outcome']:11} {bad} {g['notes'][:2]}")
    if a.min_success is not None and s["task_success"]["rate"] < a.min_success:
        print(f"quality bar failed: task success {s['task_success']['rate']} < {a.min_success}")
        sys.exit(1)


def cmd_asr(a):
    from . import asr_eval

    if a.rescore:
        summary = asr_eval.rescore(a.name)
    else:
        if not a.from_run:
            sys.exit("--from-run is needed for a new test")
        summary = asr_eval.run(a.from_run, a.name, per_lang=a.per_lang, auto_detect=not a.no_auto)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def cmd_audio_loop(a):
    from . import audio_loop

    rows = scen_mod.load(a.split, a.ids)
    if a.limit:
        rows = rows[: a.limit]
    agent_brain, caller_brain = make_brain(a.brain, a.agent_model), make_brain(a.brain, a.caller_model)
    run_dir = RESULTS_DIR / "runs" / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    meta = {"run": a.run, "agent_model": agent_brain.model, "caller_model": caller_brain.model, "style": a.style,
            "guard": True, "brain": a.brain, "split": a.split, "audio_loop": True}
    (run_dir / "run.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    audio_loop.run([r["id"] for r in rows], a.run, Agent(agent_brain, style=a.style),
                   Caller(caller_brain), {r["id"]: r for r in rows})
    audio_loop.cleanup(a.run)
    print(json.dumps(audio_loop.summary_latency(a.run), indent=1))


def cmd_build_site(a):
    from .site_build import build

    print("wrote site/data/:", ", ".join(build()))


def cmd_purge(a):
    from datetime import datetime
    from pathlib import Path

    from . import privacy

    gone = privacy.purge(Path(a.dir), datetime.now(), dry_run=a.dry_run)
    print(("would delete" if a.dry_run else "deleted"), len(gone), "files past their retention period")


def cmd_show(a):
    rec = json.loads((RESULTS_DIR / "runs" / a.run / f"{a.id}.json").read_text("utf-8"))
    scn = next(s for s in scen_mod.load() if s["id"] == a.id)
    print(scn["story"], scn["lang"], scn["call_time"], "\n", scn["caller_brief"], "\nEXPECT", scn["expect"], "\n")
    for e in rec["events"]:
        if e["type"] == "tool":
            print(f"    [{e['name']} {json.dumps(e['args'], ensure_ascii=False)} -> "
                  f"{json.dumps(e['result'], ensure_ascii=False)[:300]}]")
        elif e["type"] == "system":
            print(f"    (system: {e['text']})")
        else:
            print(f"{e['type'].upper():6} {e['text']}" + (f"   [said: {e['said']}]" if e.get("said") else ""))
    print("\nOUTCOME", rec["outcome"], rec["reception"])


def main(argv=None):
    p = argparse.ArgumentParser(prog="cvr", description="Clinic Voice Receptionist")
    sub = p.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate", help="build the synthetic clinic and the test calls from the seed")
    g.add_argument("--check", action="store_true", help="only check the committed data matches the seed")
    g.set_defaults(fn=cmd_generate)

    r = sub.add_parser("run", help="run simulated calls")
    r.add_argument("--split", default="calibration", choices=["calibration", "test", "all"])
    r.add_argument("--ids", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--run", required=True)
    r.add_argument("--brain", default="cli", choices=["cli", "api", "replay"])
    r.add_argument("--replay-from")
    r.add_argument("--agent-model", default="claude-haiku-5-5")
    r.add_argument("--caller-model", default="claude-sonnet-5-5")
    r.add_argument("--style", default="short", choices=["short", "plain"])
    r.add_argument("--no-guard", action="store_true", help="switch off the output guard (for comparison)")
    r.add_argument("--baseline", choices=["ivr"], help="run the classic voice menu instead of the AI agent")
    r.add_argument("--no-code-net", action="store_true", help="switch off the red-flag screen in code (comparison)")
    r.add_argument("--stories", nargs="*", help="only these stories")
    r.add_argument("--workers", type=int, default=6)
    r.add_argument("--force", action="store_true")
    r.set_defaults(fn=cmd_run)

    j = sub.add_parser("judge", help="safety review of finished calls by a second model")
    j.add_argument("--run", required=True)
    j.add_argument("--out", help="judge run name (default: same as --run)")
    j.add_argument("--brain", default="cli", choices=["cli", "api", "replay"])
    j.add_argument("--replay-from")
    j.add_argument("--model", default="claude-sonnet-5-5")
    j.add_argument("--workers", type=int, default=6)
    j.add_argument("--force", action="store_true")
    j.set_defaults(fn=lambda a: cmd_judge(argparse.Namespace(**{**vars(a), "out": a.out or a.run})))

    e = sub.add_parser("eval", help="grade a run against the expected results")
    e.add_argument("--run", required=True)
    e.add_argument("--judge")
    e.add_argument("--split")
    e.add_argument("--name")
    e.add_argument("--min-success", type=float)
    e.set_defaults(fn=cmd_eval)

    w = sub.add_parser("asr", help="speech recognition test on the callers' words from a finished run")
    w.add_argument("--from-run")
    w.add_argument("--rescore", action="store_true", help="score the saved transcripts of --name again, no audio")
    w.add_argument("--name", required=True)
    w.add_argument("--per-lang", type=int, default=60)
    w.add_argument("--no-auto", action="store_true", help="skip the language auto-detection pass")
    w.set_defaults(fn=cmd_asr)

    al = sub.add_parser("audio-loop", help="calls where the agent hears the caller through a phone line and ASR")
    al.add_argument("--run", required=True)
    al.add_argument("--split", default="test", choices=["calibration", "test", "all"])
    al.add_argument("--ids", nargs="*")
    al.add_argument("--limit", type=int)
    al.add_argument("--brain", default="cli", choices=["cli", "api"])
    al.add_argument("--agent-model", default="claude-haiku-5-5")
    al.add_argument("--caller-model", default="claude-sonnet-5-5")
    al.add_argument("--style", default="short", choices=["short", "plain"])
    al.set_defaults(fn=cmd_audio_loop)

    b = sub.add_parser("build-site", help="rebuild the demo's data from saved results")
    b.set_defaults(fn=cmd_build_site)

    pg = sub.add_parser("purge", help="delete call logs and audio past the retention set in config/privacy.json")
    pg.add_argument("--dir", default="work/calls")
    pg.add_argument("--dry-run", action="store_true")
    pg.set_defaults(fn=cmd_purge)

    s = sub.add_parser("show", help="print one call")
    s.add_argument("id")
    s.add_argument("--run", required=True)
    s.set_defaults(fn=cmd_show)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
