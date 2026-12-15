#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Test release gates with an in-memory GitHub API and scratch archives."""
import hashlib
from pathlib import Path
import tempfile
from unittest import TestCase, main, mock
import zipfile
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import publish as p

COMMIT="a"*40
RUN="2918"


class Publish(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.payload={p.BUNDLE: b"win-zip",p.BUNDLE+".sha256":b"checksum"}
        self.expected={n:(len(b),hashlib.sha256(b).hexdigest()) for n,b in self.payload.items()}
        for n,b in self.payload.items():
            (self.folder/n).write_bytes(b)
        self.id=9
        self.api_endpoint=p.PREFIX+"/releases/9"
        self.live=dict(
            id=self.id,tag_name=p.TAG,target_commitish=COMMIT,
            url="https://api.github.com/"+self.api_endpoint,
            html_url=p.GITHUB+p.REPO+"/releases/tag/"+p.TAG,name=p.TITLE,body=p.notes(COMMIT),
            assets=[],draft=True)
        self.call=[]

    def fake_host(self, special=None):
        def api(endpoint):
            if endpoint==self.api_endpoint:
                return self.live
            if special:
                return special(endpoint)
            raise AssertionError(endpoint)
        def write(endpoint,verb,fields):
            self.call.append(f"{verb} {endpoint}")
            if verb=="POST":
                for k,v in fields.items():
                    if k!="prerelease":
                        self.assertEqual(self.live[k],v)
                return self.live
            self.assertEqual(fields,{"draft":False})
            self.live["draft"]=False
            return self.live
        def gh(*args, raw=None):
            if "--paginate" in args:
                return b"[[]]"
            if "--input" in args:
                name=Path(args[-1]).name
                size,_=self.expected[name]
                item=dict(id=len(self.live["assets"])+1,name=name,size=size)
                self.live["assets"].append(item)
                self.call.append("UPLOAD "+name)
                return p.json.dumps(item).encode()
            self.assertEqual(args[1],"Accept: application/octet-stream")
            name=self.live["assets"][int(args[-1].rsplit("/",1)[1])-1]["name"]
            self.call.append("VERIFY "+name)
            return self.payload[name]
        return mock.patch.multiple(p,api=api,write_api=write,gh=gh,
                                   tags=mock.Mock(),require_main=mock.Mock())

    def test_patch_draft_only_after_verified_bytes(self):
        with self.fake_host(),mock.patch("builtins.print"):
            p.publish(self.folder,COMMIT,self.expected)
        self.assertEqual([s.split()[0] for s in self.call],["POST","UPLOAD","UPLOAD","VERIFY","VERIFY","PATCH"])
        self.assertFalse(self.live["draft"])

    def test_unrelated_assets_fail_closed(self):
        self.live["assets"]=[dict(name="example.exe")]
        with self.fake_host(), self.assertRaisesRegex(ValueError,"Unexpected existing release assets"):
            p.publish(self.folder,COMMIT,self.expected)
        self.assertEqual(len(self.call),1)
        self.assertTrue(self.live["draft"])

    def test_corrupted_server_download_never_publishes(self):
        data=self.expected.copy()
        p1=self.folder/p.BUNDLE
        def changes_after_upload(endpoint,verb,fields):
            # Arrange mismatch in the fake download, not in the local checked file.
            self.payload[p.BUNDLE]=b"not-zip"
            return self.live
        with self.fake_host(),mock.patch.object(p,"write_api",side_effect=changes_after_upload),              self.assertRaisesRegex(ValueError,"Server asset differs"):
            self.assertEqual(data[p.BUNDLE][1],p.digest(p1))
            p.publish(self.folder,COMMIT,data)
        self.assertTrue(self.live["draft"])
        self.assertFalse(any(s.startswith("PATCH") for s in self.call))

    def test_malformed_sidecar_rejected_without_processing(self):
        with mock.patch.object(p,"git",return_value=COMMIT.encode()),              self.assertRaisesRegex(ValueError,"Asset checksum mismatch"):
            p.check_release_archive(self.folder,COMMIT)

    def test_unsafe_and_case_ambiguous_names_rejected(self):
        for names in [("../private",),("source/file","SOURCE/FILE"),("C:\\bad.txt",),("/unexpected",)]:
            mem=p.io.BytesIO()
            with zipfile.ZipFile(mem,"w") as z:
                for n in names:
                    z.writestr(n,b"x")
            with zipfile.ZipFile(mem) as z, self.assertRaisesRegex(ValueError,"Unsafe"):
                p.files_of(z)

    def test_stale_commit_or_nonpush_run_rejected(self):
        for override in [dict(head_sha="b"*40),dict(event="workflow_dispatch"),dict(head_branch="dev"),
                         dict(conclusion=None),dict(head_repository={"full_name":"another/kinu"})]:
            run=dict(id=int(RUN),workflow_id=12,event="push",head_branch="main",head_sha=COMMIT,
                     status="completed",conclusion="success",head_repository=dict(full_name=p.REPO))
            run.update(override)
            with mock.patch.object(p,"api",side_effect=[{"id":12},run]),self.assertRaisesRegex(ValueError,"Expected the successful Windows"):
                p.require_run(COMMIT,RUN)

    def test_dispatch_inputs_never_shell_interpolated(self):
        with self.assertRaisesRegex(ValueError,"numeric"):
            p.require_run(COMMIT,"; app")
        with self.assertRaisesRegex(ValueError,"current full"):
            p.require_main("$(oops)")

if __name__=="__main__":
    main()
