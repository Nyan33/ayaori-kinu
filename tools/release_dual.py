#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Package future Kinu tags and publish only a complete native pair."""
import argparse
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from urllib.parse import quote
import zipfile

from factory import install, collect
from stage import SDK, digest, release, source_version, validate
from linux_v1_0 import (check_inventory, check_snapshot, checked_tree,
                       fetch_snapshot, git, members, need, sha)
from publish import api, gh, write_api

ROOT = Path(__file__).resolve().parents[1]
REPO = "Nyan33/ayaori-kinu"
API = f"repos/{REPO}"
PLATFORMS = {
    "windows-x86_64": ("Windows-x64", "dll", "Windows"),
    "linux-x86_64": ("Linux-x64", "so", "Linux"),
}
PACK_DOCS = ("LICENSE", "ORIGIN.md", "docs/factory.md", "docs/studio-editor.png")
PROOF = "native-proof.json"


def revision(repo):
    return git(repo,"rev-parse","HEAD").decode().strip()


def require_native(target):
    need(platform.system()==PLATFORMS[target][2] and
         platform.machine().lower() in ("amd64","x86_64") and
         os.environ.get("RUNNER_OS")==PLATFORMS[target][2] and
         os.environ.get("RUNNER_ARCH")=="X64",
         "Native x64 runner required; a cross build cannot certify this package")


def source_tree(repo,commit):
    tree=git(repo,"rev-parse","HEAD^{tree}").decode().strip()
    return checked_tree(repo,commit,tree)


def exact_license(src,commit,sdk,sdk_commit):
    # Checkout text filters can give the same tracked LICENSE different EOLs
    # on Windows. Compare the immutable blobs; ship the exact Kinu blob bytes.
    license_bytes=git(src,"show",f"{commit}:LICENSE")
    need(git(sdk,"show",f"{sdk_commit}:LICENSE")==license_bytes,
         "SDK license changed: review both licenses and notices")
    return license_bytes


class Bundle:
    def __init__(self,src,sdk,*,preview=False):
        self.preview=preview
        self.src=src.resolve()
        self.sdk=sdk.resolve()
        self.commit=revision(self.src)
        self.version=source_version(self.src)
        need(re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}",self.version),
             "Use a canonical numeric release version")
        self.tag="v"+self.version
        self.sdk_commit=revision(self.sdk)
        need(self.sdk_commit==SDK,"Unexpected pinned SDK")
        ref=self.commit if preview else "refs/tags/"+self.tag
        self.source_url=f"https://github.com/{REPO}/archive/{ref}.zip"
        self.sdk_url=f"https://github.com/Nyan33/ayaori-plugin-sdk/archive/{SDK}.zip"
        self.source_links=(
            ("Native CI preview only. This is not a published release.\n\n" if preview else "")
            +"Kinu and the linked Ayaori SDK are GPL-3.0-only. See LICENSE and ORIGIN.md.\n\n"
            f"Complete Kinu Corresponding Source ({self.commit}):\n{self.source_url}\n"
            f"Immutable Kinu fallback: https://github.com/{REPO}/archive/{self.commit}.zip\n"
            f"Complete Ayaori SDK source ({SDK}):\n{self.sdk_url}\n\n"
            "Extract both archives into neighboring Kinu and AyaoriPluginSDK directories.\n"
            "For Linux x64, from Kinu:\n"
            "  cmake -S . -B build -G Ninja -DKINU_SDK=../AyaoriPluginSDK -DCMAKE_BUILD_TYPE=Release\n"
            "  cmake --build build --parallel 3\n"
            "For Windows x64, from Kinu in PowerShell with Visual Studio 2022 and x64 C++ tools:\n"
            "  cmake -S . -B build -A x64 -DKINU_SDK=../AyaoriPluginSDK\n"
            "  cmake --build build --config Release --parallel 3\n"
            "Factory assets are in presets/ and the recipes in tools/design/. See README.md and ORIGIN.md.\n"
        ).encode()
        self.docs={name:(self.src/name).read_bytes() for name in PACK_DOCS if name!="LICENSE"}
        self.docs["LICENSE"]=exact_license(self.src,self.commit,self.sdk,self.sdk_commit)
        self.docs.update({"SOURCE.txt":self.source_links,
                          "Kinu.ayplug/LICENSE":self.docs["LICENSE"],
                          "Kinu.ayplug/SOURCE.txt":self.source_links,
                          "Kinu.ayplug/ORIGIN.md":self.docs["ORIGIN.md"]})
        self.factory={"Kinu.ayplug/"+n:p for n,p in collect(self.src/"presets").items()}
        self.count=len(self.factory)//2

    def name(self,target):
        return f"Kinu-{self.version}-{PLATFORMS[target][0]}.zip"

    def readme(self,target):
        return (f"Kinu {self.version} for {PLATFORMS[target][0]}\n\n"
                "Extract this ZIP. Keep the entire Kinu.ayplug directory and its neighboring\n"
                "Kinu.ayplug.sha256. Add the parent folder in an AYP3-compatible Ayaori Studio.\n"
                "Add Kinu as an instrument and choose Factory in its parameter window.\n\n"
                f"{self.count} factory sounds. No extra sample pack.\n"
                "See SOURCE.txt for the exact public sources and build instructions.\n").encode()

    def pack(self,raw,target,stage,out,extracted):
        pin=validate(raw,target,version=self.version)
        need(not git(self.src,"status","--porcelain","--untracked-files=no")
             and not git(self.sdk,"status","--porcelain","--untracked-files=no"),
             "Tracked source or SDK changes")
        stage.mkdir()
        plugin=stage/"Kinu.ayplug"
        shutil.copytree(raw,plugin)
        shutil.copyfile(pin,stage/pin.name)
        install(self.src/"presets",plugin)
        for name,value in (self.docs|{"README.txt":self.readme(target)}).items():
            p=stage/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(value)
        sums="".join(f"{digest(p)}  {p.relative_to(stage).as_posix()}\n"
                     for p in sorted(stage.rglob("*")) if p.is_file())
        (stage/"SHA256SUMS").write_bytes(sums.encode())
        release(stage,out,target,extracted,version=self.version)
        return self.check(out,target)

    def check(self,folder,target):
        name=self.name(target)
        f=folder/name
        c=folder/(name+".sha256")
        need(f.is_file() and c.is_file() and not f.is_symlink() and not c.is_symlink()
             and 0<f.stat().st_size<=64*1024*1024 and c.stat().st_size<256,
             "Unexpected archive size or layout: "+name)
        sha_=digest(f)
        need(c.read_bytes()==f"{sha_}  {name}\n".encode(),"ZIP checksum mismatch: "+name)
        suffix=PLATFORMS[target][1]
        module="Kinu."+suffix
        module_path="Kinu.ayplug/"+module
        expected_docs=self.docs|{"README.txt":self.readme(target)}
        expected=expected_docs.keys()|self.factory.keys()|{
            module_path,"Kinu.ayplug/manifest.json","Kinu.ayplug.sha256","SHA256SUMS"}
        with zipfile.ZipFile(f) as z:
            need(members(z)==expected,"Unexpected install archive inventory: "+name)
            check_inventory(z,expected)
            data=z.read(module_path)
            if suffix=="dll":
                need(data[:2]==b"MZ" and len(data)>=64,"Not Windows PE x64")
                pos=struct.unpack_from("<I",data,60)[0]
                need(data[pos:pos+6]==b"PE\0\0\x64\x86","Not Windows PE x64")
            else:
                need(data[:6]==b"\x7fELF\x02\x01" and data[16:20]==b"\x03\x00\x3e\x00","Not Linux ELF x64")
            module_sha=sha(data)
            meta=json.loads(z.read("Kinu.ayplug/manifest.json"))
            for k,v in dict(id="org.ayaori.kinu",abi=2,target=target,role="instrument",
                            module=module,version=self.version,sha256=module_sha).items():
                need(meta.get(k)==v,"Unexpected manifest attribute "+k)
            need(z.read("Kinu.ayplug.sha256").decode().strip()==module_sha,"Wrong installable module checksum")
            for p,src in self.factory.items():
                need(z.read(p)==src.read_bytes(),"Factory bank is not the tagged one: "+p)
            for p,raw in expected_docs.items():
                need(z.read(p)==raw,"Wrong notice or documentation: "+p)
        return {"platform":target,"run_commit":self.commit,"sdk_commit":SDK,"tag":self.tag,
                "mode":"preview" if self.preview else "tag",
                "factory_count":self.count,"archive_sha256":sha_,"checksum_sha256":digest(c),
                "module_sha256":module_sha}

    def sources(self):
        for folder,rev,url in ((self.src,self.commit,self.source_url),(self.sdk,SDK,self.sdk_url)):
            tree=source_tree(folder,rev)
            with zipfile.ZipFile(io.BytesIO(fetch_snapshot(url))) as z:
                check_snapshot(z,tree,rev)
            print(f"Verified published source archive ({len(tree)} blobs): {url}")


def read_remote_refs(container,*refs):
    args=["git","ls-remote",container,f"https://github.com/{REPO}.git",*refs]
    for attempt in range(3):
        try:
            raw=subprocess.check_output(args,timeout=18)
            break
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            if attempt==2:
                raise
    return dict(line.split("\t")[::-1] for line in raw.decode().splitlines())


def remote_tag(ctx):
    ref="refs/tags/"+ctx.tag
    refs=read_remote_refs("--tags",ref,ref+"^{}")
    need(ref in refs and refs.get(ref+"^{}",refs.get(ref))==ctx.commit,"Published tag does not resolve to this source")
    return refs[ref]


def ci_context(ctx):
    need(tuple(map(int,ctx.version.split(".")))>(1,0,0),"The v1.0.0 backfill is not a new release")
    ref="refs/tags/"+ctx.tag
    need(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_EVENT_NAME")=="push"
         and os.environ.get("GITHUB_REF")==ref,"This workflow only supports an exact matching tag push")
    event=Path(os.environ.get("GITHUB_EVENT_PATH",""))
    need(event.is_file(),"Missing tag creation event")
    origin=json.loads(event.read_bytes())
    need(origin.get("ref")==ref and origin.get("created") is True and origin.get("deleted") is False,
         "Only a newly created tag can release")
    tag_object=remote_tag(ctx)
    allowed=(ctx.commit,tag_object)
    need(os.environ.get("GITHUB_SHA") in allowed and origin.get("after") in allowed,"Wrong GitHub SHA for this tag")
    return run_identity()


def run_identity():
    run=os.environ.get("GITHUB_RUN_ID","")
    attempt=os.environ.get("GITHUB_RUN_ATTEMPT","")
    need(all(re.fullmatch(r"[1-9][0-9]{0,17}",x) for x in (run,attempt)),"Missing run identity")
    return run,attempt


def preview_context(ctx):
    requested=os.environ.get("KINU_PREVIEW_SHA","")
    ref="refs/heads/main"
    need(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
         and os.environ.get("GITHUB_REF")==ref and os.environ.get("KINU_PREVIEW_NATIVE")=="true"
         and re.fullmatch(r"[a-f0-9]{40}",requested) is not None
         and os.environ.get("GITHUB_SHA")==requested==ctx.commit,
         "Preview needs opt-in and the exact full SHA of main")
    need(read_remote_refs("--heads",ref).get(ref)==ctx.commit,"Preview main changed; select its current SHA")
    return run_identity()


def build_proof(ctx,target,build,out,run,attempt):
    require_native(target)
    windows=target=="windows-x86_64"
    output=build/"Release" if windows else build
    sdk=build/"sdk"
    exe=".exe" if windows else ""
    cli=sdk/"Release"/("ayplug"+exe) if windows else sdk/"ayplug"
    trim=sdk/"examples"/"Release"/"Trim.ayplug" if windows else sdk/"examples"/"Trim.ayplug"
    commands=[["ctest","--test-dir",str(build),"--output-on-failure","--no-tests=error"]
              + (["-C","Release"] if windows else [])]
    for test in ("factory_package.py","release_dual.py"):
        commands.append([sys.executable,"-B",str(ctx.src/"tests"/test)])
    for c in commands:
        subprocess.run(c,check=True)
    with tempfile.TemporaryDirectory(dir=build,prefix="slim-") as work:
        w=Path(work)
        staged=w/"unpacked"
        result=ctx.pack(output/"Kinu.ayplug",target,w/"stage",out,staged)
        log=subprocess.check_output([str(output/("kinu_factory_host"+exe)),"proof",str(staged/"Kinu.ayplug")],text=True)
        print(log,end="")
        need(f"{ctx.count} factory patches recalled, rendered and compared." in log.splitlines(),
             "Native host did not verify every factory sound")
        subprocess.run(["cmake",f"-Dhost={cli}",f"-Dsynth={staged/'Kinu.ayplug'}",f"-Dtrim={trim}",
                        f"-Dpatch={build/'Presets/Crosswind.kinu'}",f"-Dscratch={w/'proof'}",
                        "-P",str(ctx.src/"tests/cli.cmake")],check=True)
    result.update(run_id=run,run_attempt=attempt,native_os=PLATFORMS[target][2],native_arch="X64")
    (out/PROOF).write_text(json.dumps(result,sort_keys=True)+"\n",encoding="ascii")


def verify_matrix(ctx,folder,run,attempt):
    expected={f"kinu-{name}-{run}-{attempt}":name for name in PLATFORMS}
    need({p.name for p in folder.iterdir()}==expected.keys(),"Expected both native artifacts from this exact attempt")
    result={}
    for dirname,target in expected.items():
        path=folder/dirname
        name=ctx.name(target)
        need(path.is_dir() and not path.is_symlink()
             and {p.name for p in path.iterdir()}=={name,name+".sha256",PROOF},
             f"Wrong assets for {target}")
        proof=path/PROOF
        need(proof.is_file() and not proof.is_symlink() and proof.stat().st_size<4096,"Missing native proof")
        want=ctx.check(path,target)
        want.update(run_id=run,run_attempt=attempt,native_os=PLATFORMS[target][2],native_arch="X64")
        need(json.loads(proof.read_bytes())==want,"Native result mismatches this run, platform or archive")
        result[name]=(path/name,want["archive_sha256"])
        result[name+".sha256"]=(path/(name+".sha256"),want["checksum_sha256"])
    return result


def release_notes(ctx):
    return (f"{ctx.count} built-in factory sounds. Download the ZIP for your platform and keep Kinu.ayplug intact.\n\n"
            f"Complete Corresponding Source: [Kinu {ctx.tag}]({ctx.source_url}) and [Ayaori SDK]({ctx.sdk_url}).\n"
            f"Kinu commit: {ctx.commit}\nSDK commit: {SDK}\n")


def publish(ctx,folder,run,attempt):
    need(not ctx.preview and os.environ.get("GITHUB_EVENT_NAME")=="push","Only tag pushes can publish; manual preview cannot")
    # Nothing reaches the release API before the entire pair and public source
    # downloads have been verified.
    files=verify_matrix(ctx,folder,run,attempt)
    ctx.sources()
    remote_tag(ctx)
    title="Kinu "+ctx.version
    notes=release_notes(ctx)
    base=API+"/releases"
    pages=json.loads(gh("--paginate","--slurp",base+"?per_page=100"))
    existing=[r for page in pages for r in page if r["tag_name"]==ctx.tag]
    need(len(existing)<=1,"Ambiguous existing release")
    if existing:
        rid=existing[0]["id"]
    else:
        draft=write_api(base,"POST",dict(tag_name=ctx.tag,target_commitish=ctx.commit,name=title,
                                        body=notes,draft=True,prerelease=False))
        need(draft["draft"] and draft["tag_name"]==ctx.tag,"Unexpected draft")
        rid=draft["id"]
    need(type(rid) is int and rid>0,"Invalid release ID")
    endpoint=base+"/"+str(rid)
    def read():
        value=api(endpoint)
        # GitHub can ignore target_commitish for an existing tag. The actual
        # peeled ref is checked before, during and after release publication.
        need((value["id"],value["tag_name"],value["name"])==(rid,ctx.tag,title) and value["body"].strip()==notes.strip()
             and value["url"]=="https://api.github.com/"+endpoint and not value["prerelease"],
             "Existing release is not this exact submission")
        assets={a["name"]:a for a in value["assets"]}
        need(len(assets)==len(value["assets"]) and assets.keys()<=files.keys(),"Unexpected release assets")
        return value,assets
    first,assets=read()
    need(first["draft"] or assets.keys()==files.keys(),"Never append to an already published release")
    def matches(name,entry):
        path,sha_=files[name]
        need(type(entry["id"]) is int and entry["id"]>0 and entry["name"]==name and entry["digest"]=="sha256:"+sha_
             and entry["size"]==path.stat().st_size and entry["state"]=="uploaded",
             "Existing/uploaded file conflicts: "+name)
    for n,item in assets.items():
        matches(n,item)
    for name in sorted(files.keys()-assets.keys()):
        path,sha_=files[name]
        need(digest(path)==sha_,"Verified artifact changed")
        url=f"https://uploads.github.com/{endpoint}/assets?name={quote(name)}"
        mime="application/zip" if name.endswith(".zip") else "text/plain"
        result=json.loads(gh("--hostname","github.com","--method","POST",url,
                             "--header","Content-Type: "+mime,"--input",str(path)))
        matches(name,result)
    release_state,assets=read()
    need(assets.keys()==files.keys(),"Only a complete matrix can be published")
    for name,entry in assets.items():
        matches(name,entry)
        raw=gh("--header","Accept: application/octet-stream",base+"/assets/"+str(entry["id"]))
        need(sha(raw)==files[name][1],"Downloaded release bytes differ: "+name)
    remote_tag(ctx)
    if release_state["draft"]:
        result=write_api(endpoint,"PATCH",{"draft":False})
        need(result["id"]==rid and not result["draft"],"Draft was not published")
    final,assets=read()
    remote_tag(ctx)
    need(not final["draft"] and assets.keys()==files.keys(),"Expected the published complete matrix")
    for name,entry in assets.items():
        matches(name,entry)
    print(final["html_url"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("preflight","build","publish"))
    parser.add_argument("--target",choices=PLATFORMS)
    parser.add_argument("--sdk",type=Path,required=True)
    parser.add_argument("--build",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    event=os.environ.get("GITHUB_EVENT_NAME")
    if args.command=="publish":
        need(event=="push","Only tag pushes can publish; manual preview cannot")
    preview=event=="workflow_dispatch"
    ctx=Bundle(ROOT,args.sdk,preview=preview)
    run,attempt=preview_context(ctx) if preview else ci_context(ctx)
    if args.command=="preflight":
        need(args.target,"Explicit native target required")
        require_native(args.target)
        if preview:
            ctx.sources()
    elif args.command=="build":
        need(args.target and args.build and args.out,"Explicit native build paths required")
        build_proof(ctx,args.target,args.build.resolve(),args.out.resolve(),run,attempt)
    else:
        need(args.out,"Explicit matrix artifact path required")
        publish(ctx,args.out.resolve(),run,attempt)


if __name__=="__main__":
    main()
