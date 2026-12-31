"""Build the static Weave explainer from a pinned, checked Forge recovery policy."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FORGE_COMMIT = "7b06bd2d0d46933627e533e22d605ccf2b839397"
NATIVE_RUN = "https://github.com/rhovision-org/rho-weave/actions/runs/45809327924"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True, help="Exact Forge source checkout")
    parser.add_argument("--forge-ref", default=FORGE_COMMIT, help="Expected exact Forge Git commit")
    parser.add_argument("--out", type=Path, required=True, help="New static output directory")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("output directory must not exist")
    actual = subprocess.check_output(["git", "-C", str(args.forge), "rev-parse", "HEAD"], text=True).strip()
    if actual != args.forge_ref:
        parser.error("Forge checkout does not match the expected source pin")
    if subprocess.check_output(["git", "-C", str(args.forge), "status", "--porcelain"], text=True).strip():
        parser.error("Forge checkout must be clean")
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(args.forge.resolve()))
    from rhoforge.partition import compile_partitioned
    from rhoweave.machine import compile_recovery
    from rhoweave.engine import Model, verify, Session

    machine, _ = compile_partitioned(json.loads((args.forge / "examples/venues.json").read_text()))
    objective = json.loads((ROOT / "examples/venue-recovery.json").read_text())
    raw, cert, policy, controller = compile_recovery(machine, objective, "free_a")
    m = Model.parse(raw)
    verify(m, cert)
    if cert["status"] != "WIN":
        raise RuntimeError("expected a winning reservation policy")
    blind_raw, blind_cert, blind_policy, blind_controller = compile_recovery(machine, {**objective, "observe": []}, "free_a")
    verify(Model.parse(blind_raw), blind_cert)
    if blind_cert["status"] != "NO_POLICY" or blind_policy is not None or blind_controller is not None:
        raise RuntimeError("blind recovery must have no exported controller")

    def trace(label):
        node = policy["initial"][label]
        session=Session(m, cert, label)
        steps=[]
        initial_rank=policy["nodes"][node]["rank"]
        while not session.done:
            action=min(session.allowed())
            choices=policy["nodes"][node]["actions"][action]
            if len(choices)!=1:
                raise RuntimeError("site walkthrough must use deterministic modeled outcomes")
            obs,node=next(iter(choices.items()))
            session.step(action, obs)
            steps.append({"action": action, "observation": obs, "rank": policy["nodes"][node]["rank"]})
        return {"initial":label,"rank":initial_rank,"steps":steps}

    lost=trace("held_a=2,issued_a=1")
    cold=trace("held_a=0,issued_a=0")
    if [s["action"] for s in lost["steps"]] != ["issue_a","issue_a"] or lost["steps"][-1]["rank"] != 0:
        raise RuntimeError("lost-reply walkthrough drifted")
    if cold["steps"][0]["action"] != "reserve_all_a":
        raise RuntimeError("cold walkthrough drifted")

    args.out.mkdir(parents=True, exist_ok=False)
    assets=args.out/"assets"; assets.mkdir()
    def asset(stem, ext, content):
        name=f"{stem}.{sha(content)[:16]}.{ext}"
        (assets/name).write_bytes(content)
        return {"file":name,"sha256":sha(content)}

    files={
        "machine":asset("forge-machine","json",canonical(machine)),
        "objective":asset("objective","json",canonical(objective)),
        "model":asset("model","json",canonical(raw)),
        "certificate":asset("certificate","json",canonical(cert)),
        "policy":asset("policy","json",canonical(policy)),
        "controller":asset("recovery","rho",controller.encode()),
        "blindModel":asset("blind-model","json",canonical(blind_raw)),
        "blindCertificate":asset("blind-certificate","json",canonical(blind_cert)),
    }
    data={
        "forgeCommit":actual,"modelHash":m.digest,
        "states":len(raw["states"]),"transitions":len(raw["transitions"]),"beliefs":len(cert["nodes"]),
        "status":cert["status"],"blindStatus":blind_cert["status"],"blindBeliefs":len(blind_cert["nodes"]),
        "blindController":False,"cases":{"lost":lost,"cold":cold},"files":files,
        "nativeRun":NATIVE_RUN,
        "compilerFiles":{
            "engine.py":sha((ROOT/"rhoweave/engine.py").read_bytes()),
            "machine.py":sha((ROOT/"rhoweave/machine.py").read_bytes()),
            "policy.mjs":sha((ROOT/"runtime/policy.mjs").read_bytes()),
        },
    }
    dat=asset("walkthrough","json",canonical(data))
    monitor=asset("policy-runtime","mjs",(ROOT/"runtime/policy.mjs").read_bytes())
    app=(ROOT/"site-src/app.mjs").read_text().replace("__POLICY_RUNTIME__",monitor["file"]).replace("__WALKTHROUGH__",dat["file"])
    app=asset("app","mjs",app.encode())
    css=asset("style","css",(ROOT/"site-src/style.css").read_bytes())
    html=(ROOT/"site-src/index.html").read_text().replace("__CSS__",css["file"]).replace("__APP__",app["file"])
    (args.out/"index.html").write_text(html)
    shutil.copyfile(ROOT/"LICENSE",args.out/"LICENSE")
    (args.out/"NOTICE.md").write_text("# Rho Weave\n\nCreated by [AixAria](https://github.com/aixaria0). Source: [Rho Weave](https://github.com/rhovision-org/rho-weave). Apache License 2.0; external software remains under its own license.\n")
    (args.out/".nojekyll").write_text("")
    (args.out/"README.md").write_text("# Rho Weave demonstration\n\nThis static site is generated from the pinned Forge reservation manifest and the current Weave compiler using `tools/build_site.py`. It is a local finite policy replay, not a live node or transaction interface. The recorded native demonstration is linked separately.\n\nForge source: `"+actual+"`. Manifest, objective, models, certificates, controller and policy are content-addressed in `assets/`. See the source repository for instructions.\n")
    print(json.dumps({"status":"WIN","blind":blind_cert["status"],"states":len(raw["states"]),
                      "transitions":len(raw["transitions"]),"beliefs":len(cert["nodes"]),
                      "policy_sha256":files["policy"]["sha256"],"data":dat["file"]},sort_keys=True))


if __name__ == "__main__":
    main()
