#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Backfill a Linux release from the immutable Kinu v1.0.0 source and SDK.

prepare and check are offline. Only attach may write to GitHub: it uploads
newly named assets to one existing release and never updates refs/releases.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
from urllib.parse import quote, urlparse
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPO = "Nyan33/ayaori-kinu"
API = f"repos/{REPO}"
TAG = "v1.0.0"
RELEASE_ID = 483992680
ENDPOINT = f"{API}/releases/{RELEASE_ID}"
TAG_SHA = "01a1581c63cfc2de9076897e37c0fc1d8ee899af"
TAG_TREE = "0da2fe6bbfdbd0d6235e21d07c5042e45d190f28"
SDK_SHA = "12a94ca7a45fdad83fcd5638ef783a53709d3899"
SDK_TREE = "6f0690d65622258e52ef09050bbfdb9b507126d6"
LINUX = "Kinu-1.0.0-Linux-x64.zip"
SOURCE = "Kinu-1.0.0-Linux-x64-SOURCE.txt"
DOWNLOAD = f"https://github.com/{REPO}/releases/download/{TAG}/"
KINUSRC = f"https://github.com/{REPO}/archive/refs/tags/{TAG}.zip"
SDKSRC = f"https://github.com/Nyan33/ayaori-plugin-sdk/archive/{SDK_SHA}.zip"
NEW = {LINUX, LINUX+".sha256", SOURCE}
WINDOWS = {
    "Kinu-1.0.0-Windows-x64.zip": (887514084,26867264,"1e7d9eaf62b6aa04f6fa16978af6f17833f94a2a17bdca57e2e31158daa2ceff"),
    "Kinu-1.0.0-Windows-x64.zip.sha256": (887514189,93,"50a092c0a00aab60ef841e626f77926f9c256a2164be0f921db7363513dd2d2c"),
}
def source_text(pipeline):
    return ("Kinu 1.0.0 for Linux x64. GPL-3.0-only; see LICENSE and ORIGIN.md.\n\n"
            f"Complete tag archive (Kinu at {TAG_SHA}):\n{KINUSRC}\n"
            f"Complete SDK 2.2 archive (Ayaori SDK at {SDK_SHA}):\n{SDKSRC}\n"
            f"Linux packaging workflow and source at {pipeline}:\n"
            f"https://github.com/{REPO}/blob/{pipeline}/.github/workflows/linux-v1.0.0.yml\n"
            f"https://github.com/{REPO}/blob/{pipeline}/tools/linux_v1_0.py\n\n"
            "Extract both source archives. Rename their top-level directories to\n"
            "Kinu and AyaoriPluginSDK and put them side by side. From their parent:\n"
            "  cmake -S Kinu -B build -G Ninja -DKINU_SDK=\"$PWD/AyaoriPluginSDK\" -DCMAKE_BUILD_TYPE=Release\n"
            "  cmake --build build --parallel 3\n"
            "  ctest --test-dir build --output-on-failure --no-tests=error\n"
            "CMake >= 3.25, C11/C++20 and Ninja are needed. No Git metadata is required to build.\n"
            "The release proof additionally uses the Studio reference revision listed in ORIGIN.md.\n"
            "All original preset inputs and recipes are in Kinu/presets/ and Kinu/tools/design/.\n"
            ).encode()
DOCS = {"README.md","LICENSE","ORIGIN.md","docs/studio-editor.png","docs/factory.md"}
FILES = {"Kinu.ayplug/manifest.json","Kinu.ayplug/Kinu.so","Kinu.ayplug.sha256"}
STAGING_SOURCES = {"Kinu-source.zip","AyaoriSDK-source.zip"}
HEAD_KEYS = ("id","tag_name","target_commitish","name","body","draft","prerelease","immutable","published_at")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],timeout=30)


def gh(*args):
    return subprocess.run(["gh","api",*args],check=True,stdout=subprocess.PIPE,timeout=120).stdout


def api(endpoint):
    return json.loads(gh(endpoint))


def checked_tree(path,rev,tree):
    full, digest = git(path,"rev-parse","HEAD","HEAD^{tree}").decode().splitlines()
    need((full,digest)==(rev,tree),"Unexpected tagged source or SDK revision")
    need(not git(path,"status","--porcelain","--untracked-files=no"),"Tracked worktree changes")
    result={}
    for row in git(path,"ls-tree","-r","-z","--full-tree",rev).decode().split("\0"):
        if not row:
            continue
        meta, name=row.split("\t",1)
        mode,kind,file_sha=meta.split()
        need(kind=="blob" and mode in ("100644","100755"),"Unexpected link/submodule in source tree")
        portable(name)
        result[name]=(file_sha,mode)
    return result


def portable(name):
    p=PurePosixPath(name)
    need(not p.is_absolute() and ".." not in p.parts and ":" not in name
         and "\\" not in name and p.as_posix()==name,"Nonportable archive entry: "+name)
    need(not re.search(r"\.blend(?:[0-9]+|\.gz)?$",name,re.I),"No Blender workfiles in releases")


def members(z):
    infos=z.infolist()
    need(len(infos)<2000 and sum(i.file_size for i in infos)<=96*1024*1024,"Unexpected archive size")
    found=set()
    files=set()
    for entry in infos:
        n=entry.filename.removesuffix("/") if entry.is_dir() else entry.filename
        portable(n)
        need(n.casefold() not in found,"Ambiguous ZIP entry: "+n)
        need(entry.external_attr>>28!=0b1010,"ZIP symlink: "+n)
        found.add(n.casefold())
        if not entry.is_dir():
            files.add(n)
    need(not z.testzip(),"Corrupt archive member")
    return files


def check_members(z,items,rev):
    need(z.comment.decode().strip()==rev and members(z)==items.keys(),"Wrong pinned source archive")
    for p,(fingerprint,_) in items.items():
        need(blob(z.read(p))==fingerprint,"Source blob does not match tag: "+p)


def check_snapshot(z,items,rev):
    """Check all public codeload bytes, not just the snapshot filename."""
    names=members(z)
    roots={p.split("/",1)[0] for p in names}
    need(len(roots)==1,"Unexpected GitHub snapshot directory")
    root=roots.pop()+"/"
    need(names=={root+p for p in items} and z.comment.decode().strip()==rev,
         "Public snapshot is not the full pinned source tree")
    for p,(fingerprint,_) in items.items():
        need(blob(z.read(root+p))==fingerprint,"Public source snapshot differs: "+p)
    return root


def fetch_snapshot(url):
    attempts=0
    while attempts<3:
        try:
            with urlopen(url,timeout=25) as response:
                target=urlparse(response.geturl())
                need(target.scheme=="https" and target.hostname=="codeload.github.com",
                     "Unexpected source archive host")
                raw=response.read(32*1024*1024+1)
            need(len(raw)<=32*1024*1024,"Unexpected public source archive size")
            return raw
        except (OSError,TimeoutError):
            attempts+=1
            if attempts==3:
                raise
    raise AssertionError("unreachable")


def write_zip(path, contents):
    """contents maps POSIX names to raw bytes and public-source executable flags."""
    with zipfile.ZipFile(path,"x") as z:
        for name,(raw,allowed_mode) in sorted(contents.items()):
            portable(name)
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=int(allowed_mode,8)<<16
            z.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED)


def archive_meta(folder,name):
    f=folder/name
    c=folder/(name+".sha256")
    need(f.is_file() and not f.is_symlink() and c.is_file() and not c.is_symlink(),"Missing ZIP or checksum")
    need(0<f.stat().st_size<=64*1024*1024 and c.stat().st_size<256,"Unexpected asset size")
    data=f.read_bytes()
    check=c.read_bytes()
    need(check==f"{sha(data)}  {name}\n".encode(),"Archive checksum mismatch: "+name)
    return {f.name:(len(data),sha(data)),c.name:(len(check),sha(check))}


def write_archive(folder,name,contents):
    dest=folder/name
    write_zip(dest,contents)
    (folder/(name+".sha256")).write_bytes(f"{sha(dest.read_bytes())}  {name}\n".encode())


def check_inventory(z,names):
    inventory={}
    for line in z.read("SHA256SUMS").decode().splitlines():
        match=re.fullmatch(r"([a-f0-9]{64})  (.+)",line)
        need(match is not None,"Malformed install/package checksum index")
        fingerprint,p=match.groups()
        need(p not in inventory,"Duplicate package checksum name")
        inventory[p]=fingerprint
    need(inventory.keys()==names-{"SHA256SUMS"},"Checksum index does not cover this archive")
    for name,value in inventory.items():
        need(sha(z.read(name))==value,"Archive member hash mismatch: "+name)


class Package:
    def __init__(self,src,sdk):
        self.src=src
        self.sdk=sdk
        self.pipeline=git(ROOT,"rev-parse","HEAD").decode().strip()
        self.notice=source_text(self.pipeline)
        self.tag_tree=checked_tree(src,TAG_SHA,TAG_TREE)
        self.sdk_tree=checked_tree(sdk,SDK_SHA,SDK_TREE)
        # Read the checked-in bank inventory implementation from this exact tag.
        import importlib.util
        spec=importlib.util.spec_from_file_location("kinu_tag_factory",src/"tools/factory.py")
        factory=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(factory)
        self.factory={"Kinu.ayplug/"+n:p for n,p in factory.collect(src/"presets").items()}
        need(sum(n.endswith(".aypreset") for n in self.factory)==108 and len(self.factory)==216,
             "Unexpected factory preset/media count")
        self.install=FILES|DOCS|self.factory.keys()|{"SHA256SUMS"}

    def verify_install(self,z,slim):
        names=members(z)
        expected=self.install|({"SOURCE.txt"} if slim else STAGING_SOURCES)
        need(names==expected,"Unexpected install archive layout")
        check_inventory(z,names)
        binary=z.read("Kinu.ayplug/Kinu.so")
        need(binary[:6]==b"\x7fELF\x02\x01" and binary[16:20]==b"\x03\x00\x3e\x00",
             "Expected a native Linux x86-64 ELF shared module")
        module_sha=sha(binary)
        m=json.loads(z.read("Kinu.ayplug/manifest.json"))
        for k,v in dict(id="org.ayaori.kinu",abi=2,target="linux-x86_64",role="instrument",
                        module="Kinu.so",version="1.0.0",sha256=module_sha).items():
            need(m.get(k)==v,"Unexpected manifest attribute "+k)
        need(z.read("Kinu.ayplug.sha256").decode().strip()==module_sha,"Wrong installable module checksum")
        for p,src in self.factory.items():
            need(z.read(p)==src.read_bytes(),"Factory bank is not the tagged one: "+p)
        for p in DOCS:
            expected=(self.src/p).read_bytes()
            if p=="README.md" and slim:
                expected=rewrite_readme(expected)
            need(z.read(p)==expected,"Wrong install documentation: "+p)
        if slim:
            need(z.read("SOURCE.txt")==self.notice,"Missing corresponding-source directions")
        return module_sha

    def verify_public_sources(self,from_kinu=None,from_sdk=None,unpack=None):
        for name,path,url,tree,revision in (("Kinu",from_kinu,KINUSRC,self.tag_tree,TAG_SHA),
                 ("AyaoriPluginSDK",from_sdk,SDKSRC,self.sdk_tree,SDK_SHA)):
            raw=path.read_bytes() if path else fetch_snapshot(url)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                prefix=check_snapshot(z,tree,revision)
                if unpack is not None:
                    repo=unpack/name
                    repo.mkdir()
                    for p in tree:
                        dest=repo/p
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        dest.write_bytes(z.read(prefix+p))
                print(f"{name}: verified {len(tree)} published source blobs at {revision}; ZIP SHA-256 {sha(raw)}")

    def prepare(self,older,out,unpack):
        archive_meta(older,LINUX)
        bundle={}
        with zipfile.ZipFile(older/LINUX) as z:
            binary_sha=self.verify_install(z,False)
            for p in self.install-{"SHA256SUMS"}:
                raw=z.read(p)
                bundle[p]=(rewrite_readme(raw) if p=="README.md" else raw,"100644")
            for name,old,revision,tree in (("Kinu","Kinu-source.zip",TAG_SHA,self.tag_tree),
                                           ("AyaoriPluginSDK","AyaoriSDK-source.zip",SDK_SHA,self.sdk_tree)):
                with zipfile.ZipFile(io.BytesIO(z.read(old))) as tagged:
                    check_members(tagged,tree,revision)
        bundle["SOURCE.txt"]=(self.notice,"100644")
        sums="".join(f"{sha(value[0])}  {p}\n" for p,value in sorted(bundle.items()))
        bundle["SHA256SUMS"]=(sums.encode(),"100644")
        out.mkdir()
        (out/SOURCE).write_bytes(self.notice)
        write_archive(out,LINUX,bundle)
        verify=self.check(out)
        with zipfile.ZipFile(out/LINUX) as z:
            need(self.verify_install(z,True)==binary_sha,"Repacking changed the tested ELF")
            unpack.mkdir()
            z.extractall(unpack)
        return verify

    def check(self,out):
        need({p.name for p in out.iterdir()}==NEW,"Unexpected set of Linux release outputs")
        notice=(out/SOURCE).read_bytes()
        need(not (out/SOURCE).is_symlink() and notice==self.notice,"Wrong public source directions")
        result=archive_meta(out,LINUX)|{SOURCE:(len(notice),sha(notice))}
        with zipfile.ZipFile(out/LINUX) as z:
            module_sha=self.verify_install(z,True)
        print(f"Native ELF {module_sha}; 108 presets and their 108 media banks; source links beside the ZIP")
        print(json.dumps({k:{"bytes":v[0],"sha256":v[1]} for k,v in sorted(result.items())}))
        return result


def rewrite_readme(raw):
    a=raw.find(b"1. Download the Windows")
    b=raw.find(b"Kinu is an **AyPlug ABI 2**")
    need(0<=a<b,"No unique README install section")
    guide=("1. Extract the Linux x64 ZIP. Keep `Kinu.ayplug/` intact, with its\n"
           "   manifest, module, Presets/ and media/. Keep `Kinu.ayplug.sha256` next to it.\n"
           "2. Add the parent folder to a compatible [Ayaori Studio](https://github.com/Nyan33/ayaori) build.\n"
           "   Add Kinu as an instrument, open its parameter window, and choose **Factory**.\n"
           "   The Factory menu requires a host with AYP3 support.\n"
           f"3. [Matching Kinu source]({KINUSRC}) and [matching SDK source]({SDKSRC}) are separate.\n"
           "   See SOURCE.txt for the exact commits and build command.\n\n").encode()
    old=b"The ZIP also contains the matching Kinu and SDK sources. This instrument"
    rest=raw[b:]
    need(rest.count(old)==1,"No unique README source paragraph")
    return raw[:a]+guide+rest.replace(old,b"This instrument")


def sha_input(text):
    return re.fullmatch(r"[a-f0-9]{64}",text or "") is not None


def current_main():
    rev=git(ROOT,"rev-parse","HEAD").decode().strip()
    need(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main"
         and os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("GITHUB_SHA")==rev,
         "Use the main workflow_dispatch entry point")
    need(api(API+"/git/ref/heads/main")["object"]["sha"]==rev,"Workflow main moved; verify on the new main")
    return rev


def release_snapshot():
    tag=api(API+"/git/ref/tags/"+TAG)["object"]
    need(tag["type"]=="commit" and tag["sha"]==TAG_SHA,"Published tag changed")
    release=api(ENDPOINT)
    need((release["id"],release["tag_name"],release["target_commitish"])==(RELEASE_ID,TAG,TAG_SHA)
         and all(release.get(k) is False for k in ("draft","prerelease","immutable")),
         "Expected the published, mutable original Kinu v1.0.0 release")
    assets={i["name"]:i for i in release["assets"]}
    need(len(assets)==len(release["assets"]) and WINDOWS.keys()<=assets.keys()<=WINDOWS.keys()|NEW,
         "Unexpected release asset set")
    for p,(id_,size,checksum) in WINDOWS.items():
        need(matches(assets[p],p,size,checksum) and assets[p]["id"]==id_,"Original Windows asset changed: "+p)
    return {k:release[k] for k in HEAD_KEYS},assets


def require_verified_run():
    sha_=current_main()
    run_id=os.environ.get("VERIFIED_RUN","")
    requested=os.environ.get("VERIFIED_ARCHIVE_SHA","")
    need(re.fullmatch(r"[1-9][0-9]{0,17}",run_id) is not None and sha_input(requested),
         "Provide the prior native run ID and its full SHA-256")
    web=api(API+"/actions/workflows/linux-v1.0.0.yml")
    run=api(API+"/actions/runs/"+run_id)
    need(run["id"]==int(run_id) and run["workflow_id"]==web["id"] and run["event"]=="workflow_dispatch"
         and run["head_branch"]=="main" and run["head_sha"]==sha_ and run["status"]=="completed"
         and run["conclusion"]=="success" and run["head_repository"]["full_name"]==REPO,
         "This is not a successful Linux verify-only run from the exact current main")
    joblist=api(API+f"/actions/runs/{run_id}/attempts/{run['run_attempt']}/jobs?per_page=100")
    jobs={j["name"]:j for j in joblist["jobs"]}
    need(joblist["total_count"]==2 and jobs.keys()=={"verify","attach"}
         and jobs["verify"]["conclusion"]=="success" and jobs["attach"]["conclusion"]=="skipped",
         "Native Linux must have passed without attempting attachment")
    required={"Build and verify Linux and the independent Studio audio engine",
              "Verify the final installable ZIP, source links, and recall 108 factory sounds",
              "Keep the verified Linux installer, checksum and source links"}
    need(required<={s["name"] for s in jobs["verify"]["steps"] if s["conclusion"]=="success"},
         "Native Linux smoke or bundle checks did not pass")
    name="kinu-linux-x64-"+run_id
    artifacts=api(API+f"/actions/runs/{run_id}/artifacts?name={name}&per_page=100")
    need(artifacts["total_count"]==1 and len(artifacts["artifacts"])==1
         and artifacts["artifacts"][0]["name"]==name and not artifacts["artifacts"][0]["expired"],
         "Expected one non-expired verified artefact")
    return run_id,name,requested


def matches(obj,name,size,checksum):
    return (obj["name"],obj["size"],obj.get("digest"),obj["state"])==(name,size,"sha256:"+checksum,"uploaded")


def downloaded(obj,name,size,expected):
    need(type(obj["id"]) is int and obj["id"]>0 and
         matches(obj,name,size,expected),"Unexpected asset metadata on download: "+name)
    raw=gh("--header","Accept: application/octet-stream",API+"/releases/assets/"+str(obj["id"]))
    need(len(raw)==size and sha(raw)==expected,"GitHub asset bytes mismatch: "+name)


def attach(out,expected,requested):
    need(expected[LINUX][1]==requested,"Linux archive differs from the selected verified SHA-256")
    original_header,original=release_snapshot()
    for name,(size,checksum) in expected.items():
        if name in original:
            need(matches(original[name],name,size,checksum),"Conflicting existing asset, no replacements: "+name)
            downloaded(original[name],name,size,checksum)
    for name,(_,size,checksum) in WINDOWS.items():
        downloaded(original[name],name,size,checksum)
    # Publish exact source directions before offering the installer.
    for name in (SOURCE,LINUX+".sha256",LINUX):
        if name not in original:
            size,checksum=expected[name]
            path=out/name
            need(path.stat().st_size==size and sha(path.read_bytes())==checksum,"Local artifact changed")
            url=f"https://uploads.github.com/{ENDPOINT}/assets?name={quote(name)}"
            mime="application/zip" if name.endswith(".zip") else "text/plain"
            uploaded=json.loads(gh("--hostname","github.com","--method","POST",url,
                                   "--header","Content-Type: "+mime,"--input",str(path)))
            need(matches(uploaded,name,size,checksum),"Unexpected attachment: "+name)
    final_header,final=release_snapshot()
    need(final_header==original_header and final.keys()==WINDOWS.keys()|NEW,"Release metadata or file set changed")
    for name,(_,size,checksum) in WINDOWS.items():
        downloaded(final[name],name,size,checksum)
    for name,(size,checksum) in expected.items():
        downloaded(final[name],name,size,checksum)
    text=f"[Kinu v1.0.0 Linux x64]({DOWNLOAD}{LINUX})\n\nSHA-256: `{requested}`\n"
    report=os.environ.get("GITHUB_STEP_SUMMARY")
    if report:
        with Path(report).open("a",encoding="utf-8") as f:
            f.write(text)
    print(text)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=("preflight","prepare","check","check-sources","guard","attach"))
    parser.add_argument("--project",type=Path,default=Path("plugin-source"))
    parser.add_argument("--sdk",type=Path,default=Path("reference-sdk"))
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--unpack",type=Path)
    parser.add_argument("--public-kinu",type=Path)
    parser.add_argument("--public-sdk",type=Path)
    args=parser.parse_args()
    p=Package(args.project.resolve(),args.sdk.resolve())
    if args.command=="preflight":
        current_main()
        release_snapshot()
        p.verify_public_sources()
    elif args.command=="check-sources":
        p.verify_public_sources(args.public_kinu,args.public_sdk,args.unpack)
    elif args.command=="prepare":
        need(args.archive and args.out and args.unpack,"Explicit packaging paths required")
        p.prepare(args.archive,args.out,args.unpack)
    elif args.command=="check":
        need(args.out,"Explicit package directory required")
        p.check(args.out)
    else:
        run_id,name,requested=require_verified_run()
        release_snapshot()
        if args.command=="guard":
            p.verify_public_sources()
            with Path(os.environ["GITHUB_OUTPUT"]).open("a",encoding="utf-8") as f:
                f.write(f"artifact_name={name}\nrun_id={run_id}\n")
        else:
            need(args.out,"Explicit package directory required")
            attach(args.out,p.check(args.out),requested)


if __name__=="__main__":
    main()
