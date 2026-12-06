#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bind a local floor-transfer rehearsal to service observations.

Only the isolated local simulator is writable. Optional target observations
are read-only and can follow an independently supervised hardware experiment.
This tool has no device write, service-control or reboot action.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tarfile
import time

if __package__:
    from . import native_transfer_journal as journal
    from . import native_service_preflight as service
else:
    import native_transfer_journal as journal
    import native_service_preflight as service

preview=service.preview
capture=service.capture
transfer=service.transfer
floors=service.floors
FORMAT="viomi-transfer-target-observation-v2"
REPORT_KEYS={"format","binding","mode","observed_at","sample_gap_seconds",
             "probe","previous_target_sha256"}|set(service.FLAGS)

def require(ok,message):
    if not ok:
        raise ValueError(message)

def digest(value):
    return preview.sha(preview.canonical(value))

def context(workspace,normal_path,maintenance_path):
    """Validate both archives, the current local journal and source evidence."""
    root=journal.validate_root(workspace)
    with preview.exclusive_file_lock(root/".lock"):
        j,_,_,_,_,index,scratch=journal.load(root)
        mac=j["device_mac"]
        src=service.reference(root/"source.zip",mac)
        dst=service.reference(root/"target.zip",mac)
        archives=(mac,j["source_sha256"],j["target_sha256"])
        require((mac,src["archive_sha256"],dst["archive_sha256"])==archives,
                "Rehearsal archive identity changed")
        normal=service.read_report(normal_path,src)
        maintenance=service.read_report(maintenance_path,src)
        nt=service.verify_report(normal,src)
        mt=service.verify_report(maintenance,src)
        require(normal["mode"]=="normal" and maintenance["mode"]=="maintenance" and
                maintenance["transition"]=="normal_to_maintenance" and nt<mt,
                "Expected ordered source normal and maintenance observations")
        require(normal["probe"]["boot_id"]!=maintenance["probe"]["boot_id"],
                "Source maintenance reboot not observed")
        require(normal["probe"]["files"]==maintenance["probe"]["files"],
                "Source fingerprints changed across service transition")
        binding={"device_mac":mac,"source_archive_sha256":src["archive_sha256"],
                 "target_archive_sha256":dst["archive_sha256"],
                 "source_normal_sha256":digest(normal),
                 "source_maintenance_sha256":digest(maintenance)}
        return {"root":root,"archives":archives,"source":src,"target":dst,
                "normal":normal,"maintenance":maintenance,
                "binding":digest(binding),"evidence":binding,
                "local_status":journal.report(j,index,scratch)}

def rehearse(ctx,direction):
    # Re-check the archive binding under the journal's publication lock.
    # Source evidence is historical and does not authorize hardware writes.
    result=journal.run(ctx["root"],direction,expected_archives=ctx["archives"])
    return {"format":"viomi-service-bound-rehearsal-v1",
            "binding":ctx["binding"],"evidence":ctx["evidence"],
            "direction":direction,"local_rehearsal":result,
            "source_observation_chain_consistent":True,
            **service.FLAGS}

def check_target_probe(ctx,probe,mode,previous=None):
    service.verify_probe(probe,ctx["target"],mode)
    before=ctx["maintenance"]["probe"]
    # Map files change intentionally; the service script and configuration
    # hints must not change.
    for name in (service.MANAGER,*service.HINTS):
        require(probe["files"][name]==before["files"][name],
                "Service/configuration fingerprint changed during transfer")
    if mode=="maintenance":
        require(previous is None,"Unexpected prior target report")
        require(probe["boot_id"]==before["boot_id"],
                "Target maintenance observation must be from the same service boot")
    else:
        require(previous is not None,"Target normal requires target maintenance observation")
        require(probe["boot_id"] not in (before["boot_id"],ctx["normal"]["probe"]["boot_id"]),
                "New normal boot identity not observed")
        require(probe["files"]==previous["probe"]["files"],
                "Target fingerprints changed across normal reboot")
    return probe

def verify_target(ctx,report,mode,previous=None):
    require(isinstance(report,dict) and set(report)==REPORT_KEYS and
            report["format"]==FORMAT and report["binding"]==ctx["binding"] and
            report["mode"]==mode and mode in service.MODES,
            "Target report does not match this transfer evidence")
    require(all(report[k] is False for k in service.FLAGS),"Unqualified target report claims")
    require(type(report["sample_gap_seconds"]) in (int,float) and
            service.SAMPLE_GAP<=report["sample_gap_seconds"]<=120,
            "Invalid target sample interval")
    stamp=preview.captured_at(report["observed_at"])
    require(stamp>preview.captured_at(ctx["maintenance"]["observed_at"]),
            "Target observation is not after source maintenance")
    if mode=="maintenance":
        require(report["previous_target_sha256"] is None,"Unexpected predecessor")
    else:
        require(previous is not None,"Missing target maintenance observation")
        prev_stamp=verify_target(ctx,previous,"maintenance")
        require(stamp>prev_stamp and report["previous_target_sha256"]==digest(previous),
                "Target normal observation has a different or later predecessor")
    check_target_probe(ctx,report["probe"],mode,previous)
    return stamp

def read_target(ctx,path,mode,previous=None):
    fd,size=floors.regular_file(path,service.MAX_REPORT)
    with service.os.fdopen(fd,"rb") as stream:
        raw=stream.read(service.MAX_REPORT+1)
    require(len(raw)==size,"Target observation changed during read")
    result=service.json.loads(raw,object_pairs_hook=preview.unique_pairs,
                              parse_constant=preview.reject_constant)
    verify_target(ctx,result,mode,previous)
    return result

def observe_target(ctx,ssh,mode,*,previous=None,check_ha=None,
                   sleep=time.sleep,mono=time.monotonic):
    require(mode in service.MODES,"Unknown target mode")
    require(ctx["local_status"]["model_position"]=="target" and
            ctx["local_status"]["phase"]=="stable" and not ctx["local_status"]["uncommitted_scratch"],
            "First finish and verify the isolated local rehearsal")
    if mode=="normal":
        require(previous is not None,"Target normal requires target maintenance observation")
        verify_target(ctx,previous,"maintenance")
        require(callable(check_ha),"Normal observation requires fresh docked HA state")
        check_ha()
    else:
        require(previous is None,"Unexpected target predecessor")
    first=check_target_probe(ctx,service.read_probe(ssh,ctx["target"]),mode,previous)
    start=mono()
    sleep(service.SAMPLE_GAP)
    second=check_target_probe(ctx,service.read_probe(ssh,ctx["target"]),mode,previous)
    gap=mono()-start
    require(service.SAMPLE_GAP<=gap<=120 and service.same_observation(first,second),
            "Target service observations changed or interval invalid")
    if mode=="normal":check_ha()
    result={"format":FORMAT,"binding":ctx["binding"],"mode":mode,
            "observed_at":datetime.now(timezone.utc).isoformat(),
            "sample_gap_seconds":round(gap,6),"probe":first,
            "previous_target_sha256":digest(previous) if previous is not None else None,
            **service.FLAGS}
    verify_target(ctx,result,mode,previous)
    return result

def compare(ctx,maintenance,normal):
    verify_target(ctx,maintenance,"maintenance")
    verify_target(ctx,normal,"normal",maintenance)
    return {"format":"viomi-transfer-comparison-v1","binding":ctx["binding"],
            "evidence":ctx["evidence"],"local_rehearsal":ctx["local_status"],
            "source_observation_chain_consistent":True,
            "target_observation_chain_consistent":True,
            "target_persisted_bytes_match":True,
            "target_maintenance_sha256":digest(maintenance),
            "target_normal_sha256":digest(normal),
            "physical_localization_required":True,**service.FLAGS}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace",required=True,type=Path)
    parser.add_argument("--source-normal",required=True,type=Path)
    parser.add_argument("--source-maintenance",required=True,type=Path)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("rehearse")
    p.add_argument("direction",choices=("finish","rollback"))
    p.add_argument("--output",required=True,type=Path)
    p=sub.add_parser("observe-target")
    p.add_argument("--expect",choices=service.MODES,required=True)
    p.add_argument("--host",required=True)
    p.add_argument("--port",type=int,default=22)
    p.add_argument("--key",required=True,type=Path)
    p.add_argument("--known-hosts",required=True,type=Path)
    p.add_argument("--legacy-v8",action="store_true")
    p.add_argument("--entity")
    p.add_argument("--ha-url")
    p.add_argument("--previous-target",type=Path)
    p.add_argument("--confirm-stationary",action="store_true")
    p.add_argument("--output",required=True,type=Path)
    p=sub.add_parser("compare")
    p.add_argument("--target-maintenance",required=True,type=Path)
    p.add_argument("--target-normal",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    try:
        # Validate output before any simulator mutation or device observation.
        require(args.output.suffix==".json" and not args.output.exists() and
                not args.output.is_symlink(),"Use a new private report path")
        preview.private_directory(args.output.parent)
        ctx=context(args.workspace,args.source_normal,args.source_maintenance)
        if args.action=="rehearse":
            result=rehearse(ctx,args.direction)
        elif args.action=="compare":
            maint=read_target(ctx,args.target_maintenance,"maintenance")
            normal=read_target(ctx,args.target_normal,"normal",maint)
            result=compare(ctx,maint,normal)
        else:
            require(args.confirm_stationary,"Confirm existing stationary safe placement")
            previous=read_target(ctx,args.previous_target,"maintenance") if args.previous_target else None
            if args.expect=="normal":
                require(isinstance(args.entity,str) and capture.ENTITY.fullmatch(args.entity),
                        "Normal mode requires the local vacuum entity")
            ssh=capture.ssh_args(args.host,args.port,capture.key_path(args.key,True),
                                 capture.key_path(args.known_hosts),args.legacy_v8)
            result=observe_target(ctx,ssh,args.expect,previous=previous,
                     check_ha=lambda:capture.check_ha(args.entity,ctx["archives"][0],args.ha_url))
        transfer.write_report(args.output,result)
    except floors.READ_ERRORS+(subprocess.SubprocessError,tarfile.TarError):
        print("Operation refused or incomplete; inspect private evidence and simulator journal.")
        return 1
    print("PASS: private evidence report saved. No device writes performed.")
    print("Device restoration, full writer isolation and physical localization remain unverified.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
