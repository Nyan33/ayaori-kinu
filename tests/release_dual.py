#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fail-closed release matrix tests without tag creation or GitHub writes."""
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import sys
import os
import subprocess

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import release_dual as d

RUN="42"
ATTEMPT="3"
TAG="v1.1.0"
HEAD="a"*40


class Fixture:
    """Isolate the matrix/link/draft gates from the independently tested packager."""
    version="1.1.0"
    commit=HEAD
    tag=TAG
    count=108
    preview=False
    source_url="https://github.com/Nyan33/ayaori-kinu/archive/refs/tags/v1.1.0.zip"
    sdk_url=f"https://github.com/Nyan33/ayaori-plugin-sdk/archive/{d.SDK}.zip"

    def name(self,target):
        return f"Kinu-1.1.0-{d.PLATFORMS[target][0]}.zip"

    def check(self,path,target):
        n=self.name(target)
        f=path/n
        sha_=hashlib.sha256(f.read_bytes()).hexdigest()
        c=path/(n+".sha256")
        if c.read_bytes()!=f"{sha_}  {n}\n".encode():
            raise ValueError("ZIP checksum mismatch")
        return {"platform":target,"archive_sha256":sha_,"checksum_sha256":d.digest(c),"run_commit":self.commit,
                "sdk_commit":d.SDK,"tag":self.tag,"mode":"tag"}

    def sources(self):
        pass


class DualReleaseTest(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{"GITHUB_EVENT_NAME":"push"})
        env.start()
        self.addCleanup(env.stop)
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        self.ctx=Fixture()
        self.files={}
        self.assets={}
        for i,target in enumerate(d.PLATFORMS):
            folder=self.root/f"kinu-{target}-{RUN}-{ATTEMPT}"
            folder.mkdir()
            zip_=folder/self.ctx.name(target)
            side=folder/(zip_.name+".sha256")
            zip_.write_bytes(target.encode())
            side.write_bytes(f"{d.digest(zip_)}  {zip_.name}\n".encode())
            result=self.ctx.check(folder,target)
            result.update(run_id=RUN,run_attempt=ATTEMPT,native_os=d.PLATFORMS[target][2],native_arch="X64")
            (folder/d.PROOF).write_text(json.dumps(result),encoding="ascii")
            for j,p in enumerate((zip_,side),start=1):
                self.files[p.name]=p
                self.assets[p.name]=dict(id=i*2+j,name=p.name,digest="sha256:"+d.digest(p),
                                         size=p.stat().st_size,state="uploaded")
        self.rid=21
        self.endpoint=d.API+"/releases/21"

    def reject_no_api(self,rx):
        with patch.object(d,"gh") as gh,patch.object(d,"write_api") as write,              patch.object(self.ctx,"sources") as sources,self.assertRaisesRegex(ValueError,rx):
            d.publish(self.ctx,self.root,RUN,ATTEMPT)
        gh.assert_not_called()
        write.assert_not_called()
        sources.assert_not_called()

    def alter_receipt(self,target,**changes):
        p=self.root/f"kinu-{target}-{RUN}-{ATTEMPT}"/d.PROOF
        data=json.loads(p.read_bytes())
        data.update(changes)
        p.write_text(json.dumps(data),encoding="ascii")

    def test_complete_native_matrix(self):
        result=d.verify_matrix(self.ctx,self.root,RUN,ATTEMPT)
        self.assertEqual(result.keys(),self.files.keys())

    def test_missing_platform_gets_no_draft(self):
        (self.root/f"kinu-linux-x86_64-{RUN}-{ATTEMPT}").rename(self.root/"wrong")
        self.reject_no_api("both native artifacts")

    def test_wrong_attempt_gets_no_draft(self):
        self.alter_receipt("linux-x86_64",run_attempt="2")
        self.reject_no_api("mismatches")

    def test_wrong_source_commit_gets_no_draft(self):
        self.alter_receipt("windows-x86_64",run_commit="f"*40)
        self.reject_no_api("mismatches")

    def test_wrong_platform_gets_no_draft(self):
        self.alter_receipt("windows-x86_64",platform="linux-x86_64",native_os="Linux")
        self.reject_no_api("mismatches")

    def test_mangled_zip_gets_no_draft(self):
        self.files[self.ctx.name("linux-x86_64")].write_bytes(b"tampered")
        self.reject_no_api("ZIP checksum mismatch")

    def test_cross_build_cannot_attest(self):
        with patch.object(d.platform,"system",return_value="Linux"),              patch.object(d.platform,"machine",return_value="x86_64"),              patch.dict(os.environ,{"RUNNER_OS":"Linux","RUNNER_ARCH":"X64"}),              self.assertRaisesRegex(ValueError,"cross build"):
            d.require_native("windows-x86_64")

    def test_v1_0_0_cannot_be_republished(self):
        old=SimpleNamespace(version="1.0.0")
        with patch.object(d,"remote_tag") as ref,self.assertRaisesRegex(ValueError,"backfill"):
            d.ci_context(old)
        ref.assert_not_called()

    def test_version_tag_mismatch_cannot_publish(self):
        with patch.dict(os.environ,{"GITHUB_REPOSITORY":d.REPO,"GITHUB_EVENT_NAME":"push",
                                    "GITHUB_REF":"refs/tags/v1.2.0"}),              patch.object(d,"remote_tag") as ref,self.assertRaisesRegex(ValueError,"matching tag"):
            d.ci_context(self.ctx)
        ref.assert_not_called()

    def commit_license(self,name,raw):
        repo=self.root/name
        repo.mkdir()
        d.git(repo,"init","-q")
        d.git(repo,"config","core.autocrlf","false")
        (repo/"LICENSE").write_bytes(raw)
        d.git(repo,"add","LICENSE")
        d.git(repo,"-c","user.name=Fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
        return repo,d.revision(repo)

    def test_exact_license_ignores_checkout_crlf_and_preserves_committed_bytes(self):
        raw=b"Test license\nexact clauses\n"
        src,commit=self.commit_license("app",raw)
        sdk,sdk_commit=self.commit_license("sdk",raw)
        d.git(sdk,"config","core.autocrlf","true")
        (sdk/"LICENSE").write_bytes(raw.replace(b"\n",b"\r\n"))
        self.assertNotEqual((src/"LICENSE").read_bytes(),(sdk/"LICENSE").read_bytes())
        self.assertEqual(d.exact_license(src,commit,sdk,sdk_commit),raw)

    def test_exact_license_rejects_different_committed_text(self):
        src,commit=self.commit_license("app",b"Test license\nclause A\n")
        sdk,sdk_commit=self.commit_license("sdk",b"Test license\nclause B\n")
        with self.assertRaisesRegex(ValueError,"SDK license changed"):
            d.exact_license(src,commit,sdk,sdk_commit)

    def test_future_cmake_version_names_both_platforms_without_a_tag(self):
        src=self.root/"fixture-source"
        src.mkdir()
        (src/"CMakeLists.txt").write_text("project(Kinu VERSION 9.8.7 LANGUAGES C CXX)\n")
        version=d.source_version(src)
        self.assertEqual(version,"9.8.7")
        for target,(label,_,_) in d.PLATFORMS.items():
            w=self.root/target
            w.mkdir()
            stage=w/"stage"
            stage.mkdir()
            (stage/"fixture").write_text("small stage fixture")
            d.release(stage,w/"dist",target,w/"unpacked",version=version)
            name=f"Kinu-{version}-{label}.zip"
            self.assertEqual({p.name for p in (w/"dist").iterdir()},{name,name+".sha256"})

    def test_annotated_tag_uses_verified_peeled_commit(self):
        tag_object="d"*40
        ref="refs/tags/"+TAG
        output=f"{tag_object}\t{ref}\n{HEAD}\t{ref}^{{}}\n".encode()
        event=self.root/"event.json"
        event.write_text(json.dumps(dict(ref=ref,after=tag_object,created=True,deleted=False)))
        with patch.object(d.subprocess,"check_output",return_value=output), \
             patch.dict(os.environ,{"GITHUB_REPOSITORY":d.REPO,"GITHUB_EVENT_NAME":"push",
                                    "GITHUB_REF":ref,"GITHUB_SHA":tag_object,"GITHUB_EVENT_PATH":str(event),
                                    "GITHUB_RUN_ID":RUN,"GITHUB_RUN_ATTEMPT":ATTEMPT}):
            self.assertEqual(d.ci_context(self.ctx),(RUN,ATTEMPT))

    def test_existing_tag_push_rejected_before_fetching_ref(self):
        ref="refs/tags/"+TAG
        event=self.root/"event.json"
        event.write_text(json.dumps(dict(ref=ref,after=HEAD,created=False,deleted=False)))
        with patch.object(d,"remote_tag") as ref_lookup, \
             patch.dict(os.environ,{"GITHUB_REPOSITORY":d.REPO,"GITHUB_EVENT_NAME":"push",
                                    "GITHUB_REF":ref,"GITHUB_EVENT_PATH":str(event)}), \
             self.assertRaisesRegex(ValueError,"newly created tag"):
            d.ci_context(self.ctx)
        ref_lookup.assert_not_called()

    def preview_env(self):
        return {"GITHUB_REPOSITORY":d.REPO,"GITHUB_EVENT_NAME":"workflow_dispatch",
                "GITHUB_REF":"refs/heads/main","GITHUB_SHA":HEAD,
                "KINU_PREVIEW_SHA":HEAD,"KINU_PREVIEW_NATIVE":"true",
                "GITHUB_RUN_ID":RUN,"GITHUB_RUN_ATTEMPT":ATTEMPT}

    def test_manual_main_preview_accepts_historical_version_without_release(self):
        ctx=SimpleNamespace(commit=HEAD,version="1.0.0",preview=True)
        with patch.dict(os.environ,self.preview_env()), \
             patch.object(d,"read_remote_refs",return_value={"refs/heads/main":HEAD}), \
             patch.object(d,"remote_tag") as tag:
            self.assertEqual(d.preview_context(ctx),(RUN,ATTEMPT))
        tag.assert_not_called()

    def test_preview_missing_opt_in_short_sha_wrong_branch_or_stale_main_rejected(self):
        for bad in ({"KINU_PREVIEW_NATIVE":"false"},{"KINU_PREVIEW_SHA":"a123"},
                    {"KINU_PREVIEW_SHA":"b"*40},{"GITHUB_REF":"refs/heads/develop"},
                    {"GITHUB_REPOSITORY":"untrusted/fork"}):
            with self.subTest(bad=bad),patch.dict(os.environ,self.preview_env()|bad), \
                 patch.object(d,"read_remote_refs") as fetch, self.assertRaisesRegex(ValueError,"opt-in"):
                d.preview_context(self.ctx)
            fetch.assert_not_called()
        with patch.dict(os.environ,self.preview_env()), \
             patch.object(d,"read_remote_refs",return_value={"refs/heads/main":"b"*40}), \
             self.assertRaisesRegex(ValueError,"main changed"):
            d.preview_context(self.ctx)

    def test_dispatch_cannot_reach_publish_even_with_mocked_contexts(self):
        with patch.dict(os.environ,self.preview_env()), \
             patch.object(sys,"argv",["release_dual.py","publish","--sdk","sdk","--out","dist"]), \
             patch.object(d,"Bundle") as bundle,patch.object(d,"ci_context") as tag, \
             patch.object(d,"preview_context") as preview,patch.object(d,"publish") as publish, \
             patch.object(d,"write_api") as write,self.assertRaisesRegex(ValueError,"manual preview cannot"):
            d.main()
        for f in (bundle,tag,preview,publish,write):
            f.assert_not_called()

    def test_manual_cli_preview_preflight_is_read_only(self):
        with patch.dict(os.environ,self.preview_env()), \
             patch.object(sys,"argv",["release_dual.py","preflight","--target","linux-x86_64","--sdk","sdk"]), \
             patch.object(d,"Bundle") as bundle,patch.object(d,"ci_context") as tag, \
             patch.object(d,"preview_context",return_value=(RUN,ATTEMPT)) as preview, \
             patch.object(d,"require_native") as native,patch.object(d,"publish") as publish, \
             patch.object(d,"write_api") as write:
            d.main()
        ctx=bundle.return_value
        self.assertTrue(bundle.call_args.kwargs["preview"])
        preview.assert_called_once_with(ctx)
        native.assert_called_once_with("linux-x86_64")
        ctx.sources.assert_called_once_with()
        for f in (tag,publish,write):
            f.assert_not_called()

    def test_preview_context_cannot_publish_through_direct_call(self):
        self.ctx.preview=True
        with patch.object(d,"verify_matrix") as matrix,patch.object(d,"write_api") as write, \
             self.assertRaisesRegex(ValueError,"manual preview cannot"):
            d.publish(self.ctx,self.root,RUN,ATTEMPT)
        matrix.assert_not_called()
        write.assert_not_called()

    def test_preview_receipt_is_not_a_release_receipt(self):
        self.alter_receipt("linux-x86_64",mode="preview")
        self.reject_no_api("mismatches")

    def test_moved_tag_does_not_get_a_draft(self):
        ref="refs/tags/"+TAG
        data=f"{'b'*40}\t{ref}\n".encode()
        with patch.object(d.subprocess,"check_output",return_value=data), \
             self.assertRaisesRegex(ValueError,"does not resolve"):
            d.remote_tag(self.ctx)

    def test_transient_remote_error_retries_without_weakening_ref_check(self):
        ref="refs/tags/"+TAG
        data=f"{HEAD}\t{ref}\n".encode()
        with patch.object(d.subprocess,"check_output",side_effect=[
             subprocess.TimeoutExpired("git",18),data]) as read:
            self.assertEqual(d.remote_tag(self.ctx),HEAD)
        self.assertEqual(read.call_count,2)

    def mock_api(self,bad_download=False):
        release=dict(id=self.rid,url="https://api.github.com/"+self.endpoint,tag_name=TAG,
                     target_commitish="main",name="Kinu 1.1.0",body=d.release_notes(self.ctx),
                     draft=True,prerelease=False,html_url="https://github.com/"+d.REPO+"/releases/tag/"+TAG,
                     assets=[])
        ops=[]
        def update(endpoint,verb,fields):
            ops.append(verb)
            if verb=="PATCH":
                self.assertEqual(endpoint,self.endpoint)
                self.assertEqual(fields,{"draft":False})
                release["draft"]=False
            return release
        def gh(*argv):
            if "--paginate" in argv:
                return b"[[]]"
            if "--method" in argv:
                name=Path(argv[-1]).name
                ops.append("UPLOAD")
                release["assets"].append(self.assets[name])
                return json.dumps(self.assets[name]).encode()
            ops.append("DOWNLOAD")
            id_=int(argv[-1].rsplit("/",1)[1])
            name=next(k for k,a in self.assets.items() if a["id"]==id_)
            return b"mismatch" if bad_download else self.files[name].read_bytes()
        p=patch.multiple(d,remote_tag=lambda _ctx:HEAD,api=lambda _path:release,gh=gh,write_api=update)
        return p,ops

    def test_publish_only_after_four_matching_downloads(self):
        p,ops=self.mock_api()
        with p,patch("builtins.print"):
            d.publish(self.ctx,self.root,RUN,ATTEMPT)
        self.assertEqual(ops,["POST"]+["UPLOAD"]*4+["DOWNLOAD"]*4+["PATCH"])

    def test_bad_release_download_keeps_draft(self):
        p,ops=self.mock_api(bad_download=True)
        with p,self.assertRaisesRegex(ValueError,"Downloaded release bytes differ"):
            d.publish(self.ctx,self.root,RUN,ATTEMPT)
        self.assertNotIn("PATCH",ops)


if __name__=="__main__":
    unittest.main()
