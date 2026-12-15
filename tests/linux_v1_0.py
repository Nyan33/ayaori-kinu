#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Windows identity, add-only publication and public source guard tests."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import sys
import os

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import linux_v1_0 as a


class LinuxBackfill(unittest.TestCase):
    def setUp(self):
        self.release=dict(id=a.RELEASE_ID,tag_name=a.TAG,target_commitish=a.TAG_SHA,body="original",
                          name="Kinu", draft=False,prerelease=False,immutable=False,published_at="unchanged")
        self.windows={name:dict(id=id_,name=name,size=size,digest="sha256:"+h,state="uploaded")
                      for name,(id_,size,h) in a.WINDOWS.items()}
        self.release["assets"]=list(self.windows.values())
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        for name in a.NEW:
            (self.folder/name).write_bytes(name.encode())
        self.expected={name:(len(name),a.sha(name.encode())) for name in a.NEW}
        self.tag={"object":{"sha":a.TAG_SHA,"type":"commit"}}

    def test_existing_windows_id_is_immutable(self):
        r=self.release.copy()
        assets=[v.copy() for v in r["assets"]]
        assets[0]["id"]+=1
        r["assets"]=assets
        with patch.object(a,"api",side_effect=[self.tag,r]),self.assertRaisesRegex(ValueError,"Original Windows"):
            a.release_snapshot()

    def test_existing_release_must_be_mutable(self):
        bad=dict(self.release,immutable=True)
        with patch.object(a,"api",side_effect=[self.tag,bad]),self.assertRaisesRegex(ValueError,"mutable"):
            a.release_snapshot()

    def test_changed_tag_rejected(self):
        badtag={"object":{"sha":"a"*40,"type":"commit"}}
        with patch.object(a,"api",return_value=badtag),self.assertRaisesRegex(ValueError,"tag changed"):
            a.release_snapshot()

    def test_linux_digest_decision_comes_before_writes(self):
        with patch.object(a,"gh") as gh, self.assertRaisesRegex(ValueError,"selected verified SHA"):
            a.attach(self.folder,self.expected,"a"*64)
        gh.assert_not_called()

    def test_conflicting_linux_filename_never_overwritten(self):
        before=self.windows.copy()
        before[a.LINUX]=dict(name=a.LINUX,digest="sha256:wrong",size=5,state="uploaded")
        with patch.object(a,"release_snapshot",return_value=(self.release,before)),              patch.object(a,"gh") as gh, self.assertRaisesRegex(ValueError,"no replacements"):
            a.attach(self.folder,self.expected,self.expected[a.LINUX][1])
        gh.assert_not_called()

    def test_exact_append_and_verify_windows_before_and_after(self):
        tag_header={k:self.release[k] for k in a.HEAD_KEYS}
        before=self.windows.copy()
        after=before.copy()
        for i,(name,(size,digest)) in enumerate(self.expected.items()):
            after[name]={"id":1+i,"name":name,"size":size,"digest":"sha256:"+digest,"state":"uploaded"}
        operations=[]
        def fetch(_item,name,*_rest):
            operations.append(("DOWNLOAD",name))
        def gh(*argv):
            name=Path(argv[-1]).name
            operations.append((argv[3],name))
            self.assertIn(f"/releases/{a.RELEASE_ID}/assets?name={name}",argv[4])
            return json.dumps(after[name]).encode()
        with patch.object(a,"release_snapshot",side_effect=[(tag_header,before),(tag_header,after)]),              patch.object(a,"downloaded",side_effect=fetch),patch.object(a,"gh",side_effect=gh),              patch.dict(os.environ,{"GITHUB_STEP_SUMMARY":str(self.folder/"summary")}),patch("builtins.print"):
            a.attach(self.folder,self.expected,self.expected[a.LINUX][1])
        self.assertEqual([x for op,x in operations if op=="POST"],[a.SOURCE,a.LINUX+".sha256",a.LINUX])
        for name in a.WINDOWS:
            self.assertEqual(operations.count(("DOWNLOAD",name)),2)

    def test_source_links_require_exact_public_blobs(self):
        paths={"LICENSE":(a.blob(b"original"),"100644"),
               "presets/extra":(a.blob(b"bank"),"100644")}
        for cases in ({"src/LICENSE":b"original","src/presets/extra":b"bank"},
                      {"src/LICENSE":b"original"},
                      {"src/LICENSE":b"changed","src/presets/extra":b"bank"}):
            mem=io.BytesIO()
            with zipfile.ZipFile(mem,"w") as z:
                z.comment=a.TAG_SHA.encode()
                for name,raw in cases.items():
                    z.writestr(name,raw)
            with zipfile.ZipFile(mem) as z:
                if len(cases)==len(paths) and cases["src/LICENSE"]==b"original":
                    self.assertEqual(a.check_snapshot(z,paths,a.TAG_SHA),"src/")
                else:
                    with self.assertRaisesRegex(ValueError,"source tree|snapshot differs"):
                        a.check_snapshot(z,paths,a.TAG_SHA)

    def test_windows_and_sources_cannot_be_smuggled_to_linux_install(self):
        for paths in (["x","X"],["/x"],["A.blend"],["../hidden"]):
            mem=io.BytesIO()
            with zipfile.ZipFile(mem,"w") as z:
                for p in paths:
                    z.writestr(p,"example")
            with zipfile.ZipFile(mem) as z,self.assertRaises(ValueError):
                a.members(z)

    def test_moving_main_not_usable_for_attachment(self):
        here="b"*40
        wrong=dict(id=42,workflow_id=2,event="workflow_dispatch",head_branch="main",
                   head_sha="c"*40,status="completed",conclusion="success")
        with patch.object(a,"current_main",return_value=here),              patch.dict(os.environ,{"VERIFIED_ARCHIVE_SHA":"a"*64,"VERIFIED_RUN":"42"}),              patch.object(a,"api",side_effect=[{"id":2},wrong]),              self.assertRaisesRegex(ValueError,"exact current main"):
            a.require_verified_run()

    def test_readme_directions_include_both_sources(self):
        original=(b"Intro\\n1. Download the Windows pack\\nKinu is an **AyPlug ABI 2**\\n"
                  b"The ZIP also contains the matching Kinu and SDK sources. This instrument...")
        changed=a.rewrite_readme(original).decode()
        self.assertIn(a.KINUSRC,changed)
        self.assertIn(a.SDKSRC,changed)
        self.assertNotIn("Download the Windows",changed)


if __name__=="__main__":
    unittest.main()
