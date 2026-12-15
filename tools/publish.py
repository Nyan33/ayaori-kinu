#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Review and publish the exact ZIP from a green Kinu Windows main build.

Only used in the manually triggered GitHub workflow. --check is read-only
and works locally against an explicitly supplied Git commit.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import struct
import subprocess
from urllib.parse import quote
import zipfile
import io

from factory import collect, require
from stage import digest, SDK, VERSION, ROOT

REPO = "Nyan33/ayaori-kinu"
PREFIX = f"repos/{REPO}"
TAG = "v" + VERSION
BUNDLE = f"Kinu-{VERSION}-Windows-x64.zip"
ASSETS = {BUNDLE, BUNDLE+".sha256"}
TITLE = f"Kinu {VERSION} · Factory 100"
GITHUB = "https://github.com/"


def sha1_git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], timeout=30)


def gh(*args, raw=None):
    return subprocess.run(["gh", "api", *args], check=True, input=raw,
                          stdout=subprocess.PIPE, timeout=90).stdout


def api(endpoint):
    return json.loads(gh(endpoint))


def write_api(endpoint, verb, fields):
    return json.loads(gh("--method", verb, endpoint, "--input", "-",
                         raw=json.dumps(fields).encode()))


def files_of(z):
    infos = z.infolist()
    require(len(infos) <= 1500, "Too many archive members")
    seen = set()
    for f in infos:
        name = f.filename
        p = PurePosixPath(name)
        require(not p.is_absolute() and ".." not in p.parts and "\\" not in name
                and ":" not in name and name == p.as_posix()+("/" if f.is_dir() else "")
                and name.casefold() not in seen,
                f"Unsafe or ambiguous archive path: {name}")
        seen.add(name.casefold())
    require(sum(f.file_size for f in infos)<=96*1024*1024, "Archive uncompressed size too large")
    require(not z.testzip(), "Corrupt archive member")
    return {f.filename for f in infos if not f.is_dir()}


def check_release_archive(folder, commit):
    require(re.fullmatch(r"[a-f0-9]{40}", commit) is not None, "Use the full commit SHA")
    require(git("rev-parse","HEAD").decode().strip()==commit, "Local checkout is not the selected commit")
    require({p.name for p in folder.iterdir()}==ASSETS, "Unexpected release output")
    archive,sidecar=folder/BUNDLE,folder/(BUNDLE+".sha256")
    require(all(p.is_file() and not p.is_symlink() for p in (archive,sidecar)), "Missing or linked asset")
    require(0<archive.stat().st_size<=64*1024*1024, "Unexpected archive size")
    require(sidecar.read_bytes()==f"{digest(archive)}  {BUNDLE}\n".encode(), "Asset checksum mismatch")
    factory=collect(ROOT/"presets")
    with zipfile.ZipFile(archive) as z:
        actual=files_of(z)
        expected={"Kinu.ayplug/"+n for n in factory}
        expected.update({"Kinu.ayplug/Kinu.dll","Kinu.ayplug/manifest.json",
                         "Kinu.ayplug.sha256","README.md","LICENSE","ORIGIN.md",
                         "docs/studio-editor.png","docs/factory.md","Kinu-source.zip",
                         "AyaoriSDK-source.zip","SHA256SUMS"})
        require(actual==expected, "Wrong release layout")
        manifest_lines=z.read("SHA256SUMS").decode().splitlines()
        inventory={}
        for line in manifest_lines:
            match=re.fullmatch(r"([0-9a-f]{64})  (.+)",line)
            require(match is not None, "Invalid package hash listing")
            sha,p=match.groups()
            require(p not in inventory,"Duplicate package hash: "+p)
            inventory[p]=sha
        require(inventory.keys()==actual-{"SHA256SUMS"}, "Package hash file set mismatch")
        for p,sha in inventory.items():
            require(hashlib.sha256(z.read(p)).hexdigest()==sha,"Package checksum differs: "+p)
        for p,src in factory.items():
            require(z.read(f"Kinu.ayplug/{p}")==src.read_bytes(), "Mismatched release bank: "+p)
        module=z.read("Kinu.ayplug/Kinu.dll")
        require(module[:2]==b"MZ" and len(module)>=64, "Not a Windows module")
        offset=struct.unpack_from("<I",module,60)[0]
        require(module[offset:offset+6]==b"PE\0\0\x64\x86", "Not PE x64")
        module_sha=hashlib.sha256(module).hexdigest()
        manifest=json.loads(z.read("Kinu.ayplug/manifest.json"))
        for k,v in dict(id="org.ayaori.kinu",abi=2,target="windows-x86_64",role="instrument",
                        module="Kinu.dll",version=VERSION,sha256=module_sha).items():
            require(manifest.get(k)==v,"Unexpected module manifest: "+k)
        require(z.read("Kinu.ayplug.sha256").decode().strip()==module_sha, "Module pin mismatch")
        with zipfile.ZipFile(io.BytesIO(z.read("Kinu-source.zip"))) as source:
            names=files_of(source)
            require(source.comment.decode().strip()==commit, "Source archive does not name this commit")
            expected_blobs={}
            for row in git("ls-tree","-r","-z","--full-tree",commit).split(b"\0"):
                if not row:
                    continue
                meta,p=row.decode().split("\t",1)
                _,kind,sha=meta.split()
                require(kind=="blob", "Unexpected non-blob source member")
                expected_blobs[p]=sha
            require(names==expected_blobs.keys(), "Source archive file set mismatch")
            for p,sha in expected_blobs.items():
                raw=source.read(p)
                require(sha1_git_blob(raw)==sha,"Source archive blob differs: "+p)
                if p in actual and not p.startswith("Kinu.ayplug/"):
                    require(z.read(p)==raw, "Detached docs differ from tree: "+p)
        with zipfile.ZipFile(io.BytesIO(z.read("AyaoriSDK-source.zip"))) as sdk:
            require(sdk.comment.decode().strip()==SDK, "Wrong SDK archive commit")
            require("include/ayaori/aypreset.hpp" in files_of(sdk), "SDK has no AYP3")
    result={p.name:(p.stat().st_size,digest(p)) for p in (archive,sidecar)}
    print(f"Verified package: {len(factory)//2} sounds, {archive.stat().st_size} bytes, {result[BUNDLE][1]}")
    return result


def require_main(commit):
    require(re.fullmatch(r"[a-f0-9]{40}",commit) is not None and
            os.environ.get("GITHUB_REPOSITORY")==REPO and
            os.environ.get("GITHUB_REF")=="refs/heads/main" and
            os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and
            os.environ.get("GITHUB_SHA")==commit and git("rev-parse","HEAD").decode().strip()==commit,
            "Dispatch on main with the current full commit SHA")
    require(api(PREFIX+"/git/ref/heads/main")["object"]["sha"]==commit,
            "Remote main changed. Rerun after green Windows CI")


def require_run(commit, run_id):
    require(re.fullmatch(r"[1-9][0-9]{0,17}",run_id) is not None, "Use a numeric Actions run ID")
    workflow=api(PREFIX+"/actions/workflows/build.yml")
    run=api(PREFIX+"/actions/runs/"+run_id)
    require(run["id"]==int(run_id) and run["workflow_id"]==workflow["id"] and
            run["event"]=="push" and run["head_branch"]=="main" and run["head_sha"]==commit and
            run["status"]=="completed" and run["conclusion"]=="success" and
            run["head_repository"]["full_name"]==REPO,
            "Expected the successful Windows push build for this exact main")
    jobs=api(PREFIX+f"/actions/runs/{run_id}/attempts/{run['run_attempt']}/jobs?per_page=100")
    require(jobs["total_count"]==1 and len(jobs["jobs"])==1,"Unexpected Windows CI job set")
    job=jobs["jobs"][0]
    required_steps={"Build module, factory sounds and reference host",
                    "Check the factory inputs and package the complete instrument",
                    "Load every factory voice from the extracted ZIP and verify audio recall",
                    "Keep the verified platform ZIP and checksum"}
    require(job["name"]=="windows" and job["conclusion"]=="success" and
            required_steps <= {s["name"] for s in job["steps"] if s["conclusion"]=="success"},
            "Native Windows build or verification step did not pass")
    name="kinu-windows-"+commit
    artifacts=api(PREFIX+f"/actions/runs/{run_id}/artifacts?name={name}&per_page=100")
    require(artifacts["total_count"]==1 and len(artifacts["artifacts"])==1 and
            artifacts["artifacts"][0]["name"]==name and not artifacts["artifacts"][0]["expired"],
            "Expected a unique, unexpired Windows artifact")
    return name


def tags(commit, must_exist=False):
    lines=subprocess.check_output(["git","ls-remote","--tags",GITHUB+REPO+".git",
                                   "refs/tags/"+TAG,"refs/tags/"+TAG+"^{}"],timeout=30)
    actual={p:sha for sha,p in (s.split("\t") for s in lines.decode().splitlines())}
    ref="refs/tags/"+TAG
    require(not actual and not must_exist or actual.get(ref+"^{}",actual.get(ref))==commit,
            "Existing release tag targets another commit or is missing")


def notes(commit):
    return ("100 original sounds in 13 families, plus the eight Classic sounds. "
            "Includes acoustic-style pianos, electric keys, finger/pick/slap electric basses, "
            "classic subs, 808s, acid, Reese and hard basses.\n\n"
            "Download and extract the Windows x64 ZIP. Keep Kinu.ayplug intact. "
            "Factory requires a compatible AYP3 host; no external sample library or other app.\n\n"
            f"Source: {commit}\nSDK: {SDK}\n")


def publish(folder,commit,expected):
    require_main(commit)
    tags(commit)
    base=PREFIX+"/releases"
    pages=json.loads(gh("--paginate","--slurp",base+"?per_page=100"))
    existing=[r for page in pages for r in page if r["tag_name"]==TAG]
    require(len(existing)<=1,"Ambiguous existing release")
    if existing:
        rid=existing[0]["id"]
    else:
        response=write_api(base,"POST",dict(tag_name=TAG,target_commitish=commit,name=TITLE,
                                           body=notes(commit),draft=True,prerelease=False))
        require(response["draft"] and response["tag_name"]==TAG, "Unexpected draft response")
        rid=response["id"]
    require(type(rid) is int and rid>0,"Invalid release ID")
    endpoint=base+"/"+str(rid)
    def record():
        value=api(endpoint)
        require(value["id"]==rid and value["tag_name"]==TAG and
                value["target_commitish"]==commit and value["url"]=="https://api.github.com/"+endpoint and
                value["html_url"].startswith(GITHUB+REPO+"/releases/") and value["name"]==TITLE and
                value["body"].strip()==notes(commit).strip(),
                "Unexpected release or its draft was edited; do not overwrite")
        return value
    def assets(r):
        files={f["name"]:f for f in r["assets"]}
        require(len(files)==len(r["assets"]) and files.keys()<=expected.keys(),
                "Unexpected existing release assets; do not overwrite")
        return files
    release=record()
    current=assets(release)
    require(release["draft"] or current.keys()==expected.keys(),"Published release is incomplete")
    for name in sorted(expected.keys()-current.keys()):
        size,checksum=expected[name]
        path=folder/name
        require(path.stat().st_size==size and digest(path)==checksum,"Local asset changed")
        url=f"https://uploads.github.com/{endpoint}/assets?name={quote(name)}"
        mime="application/zip" if name.endswith(".zip") else "text/plain"
        result=json.loads(gh("--hostname","github.com","--method","POST",url,
                             "--header","Content-Type: "+mime,"--input",str(path)))
        require(result["name"]==name and result["size"]==size, "Unexpected uploaded asset")
    release=record()
    current=assets(release)
    require(current.keys()==expected.keys(),"Release is missing an asset")
    for name,(size,checksum) in expected.items():
        item=current[name]
        require(type(item["id"]) is int and item["id"]>0 and item["size"]==size,
                "Invalid server asset")
        raw=gh("--header","Accept: application/octet-stream",base+"/assets/"+str(item["id"]))
        require(len(raw)==size and hashlib.sha256(raw).hexdigest()==checksum,"Server asset differs: "+name)
    require_main(commit)
    tags(commit)
    if release["draft"]:
        result=write_api(endpoint,"PATCH",{"draft":False})
        require(result["id"]==rid and not result["draft"],"Draft was not published")
    tags(commit,True)
    result=record()
    require(not result["draft"] and assets(result).keys()==expected.keys(),"Release is not published")
    print(result["html_url"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight",action="store_true")
    mode.add_argument("--check",type=Path)
    mode.add_argument("--publish",type=Path)
    parser.add_argument("--commit",default=os.environ.get("RELEASE_SHA",""))
    args=parser.parse_args()
    commit=args.commit
    if args.preflight or args.publish:
        require(commit==os.environ.get("RELEASE_SHA"),"Commit must come from the dispatch input")
        require_main(commit)
        run_id=os.environ.get("WIN_RUN_ID","")
        name=require_run(commit,run_id)
        tags(commit)
        if args.preflight:
            with Path(os.environ["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as out:
                out.write(f"artifact_name={name}\nrun_id={run_id}\n")
            return
    if args.check:
        check_release_archive(args.check,commit)
    else:
        expected=check_release_archive(args.publish,commit)
        publish(args.publish,commit,expected)


if __name__=="__main__":
    main()
