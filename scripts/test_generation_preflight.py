"""Run with python3 scripts/test_generation_preflight.py. No live services or user data."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


def isolated_run():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as tmp:
        for path in (root / "Qwen_Prompt_Helper.py", root / "studio_mcp.py", root / "studio_creator.py", root / "studio_regions.py", root / "studio_workflow.py", root / "studio_comics.py", Path(__file__)):
            if getattr(path.stat(), "st_flags", 0) & 0x40000000:
                raise RuntimeError(f"Offline file: {path}")
            (Path(tmp) / path.name).write_bytes(path.read_bytes())
        env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
        return subprocess.call([sys.executable, "-I", Path(__file__).name, "--isolated"], cwd=tmp, env=env)


def load_tests(loader, tests, pattern):
    if __name__ == "__main__":
        return tests
    def run_suite():
        if isolated_run():
            raise AssertionError("Isolated generation suite failed")
    return unittest.TestSuite([unittest.FunctionTestCase(run_suite)])


class Generation(unittest.TestCase):
    def setUp(self):
        self.posts = []
        self.payloads = []
        self.gets = []
        self.info = {cls: {"input": {}} for cls in """
            CheckpointLoaderSimple UNETLoader CLIPLoader VAELoader LoraLoader LoraLoaderModelOnly
            CLIPTextEncode KSampler SaveImage EmptyLatentImage EmptyHunyuanLatentVideo
            ModelSamplingAuraFlow VAEDecode VAEDecodeTiled ModelSamplingDiscrete RescaleCFG
            SolidMask FeatherMask MaskComposite InvertMask ConditioningSetMask ConditioningCombine
            ConditioningSetAreaStrength ImageScaleBy VAEEncodeTiled VAEEncode
        """.split()}
        self.files = ["中文\\Cafe\u0301.safetensors", "A/副.pt", "B/副.pt", "新/杉.pt"]
        self.options("LoraLoader", self.files)
        self.options("LoraLoaderModelOnly", self.files)
        self.options("CheckpointLoaderSimple", ["xl"])
        self.options("UNETLoader", ["anima"])
        self.cards = {
            "a": dict(id="a", lora_name="中文/Café.safetensors", anima_lora_name="旧/杉.pt", header="blue eyes"),
            "b": dict(id="b", lora_name="A/副.pt", anima_lora_name="B/副.pt", header="red eyes", trigger_token="other"),
            "general": dict(id="general", lora_name=""),
        }
        mocks = patch.multiple(app, _COMFY_CAPS_CACHE={"ts": 0}, CHARACTERS_MAP=self.cards,
            CHARACTERS_LIST=list(self.cards.values()), _COMFY_DEVICE_TYPE="cuda",
            _urlopen_local=self.request, unload_ollama_vram=Mock(), _ensure_comfy_ws_bridge=Mock(),
            _record_comfy_job=Mock(), SMOOTH_LORA_NAME="副.pt", load_styles=lambda: {"styles": []},
            _get_style_lora_weights=lambda style: (0 if style == "zero" else .8, .5, 0))
        mocks.start()
        self.addCleanup(mocks.stop)

    def options(self, cls, names):
        self.info[cls]["input"] = {"required": {app._MODEL_INPUTS[cls]: [names]}}

    def request(self, req, timeout):
        if isinstance(req, str):
            self.gets.append(req)
            self.assertTrue(req.endswith("/object_info"))
            if self.info is None:
                raise TimeoutError()
            return io.BytesIO(json.dumps(self.info).encode())
        self.assertTrue(req.full_url.endswith("/prompt"))
        self.payloads.append(json.loads(req.data))
        self.posts.append(self.payloads[-1]["prompt"])
        return io.BytesIO(b'{"prompt_id":"job"}')

    def route(self, method="POST", path="/api/comfy/generate", payload=None, **kwargs):
        self.assertEqual(method, "POST")
        self.assertIn(path, ("/api/comfy/generate", "/api/gallery/upscale"))
        h = app.Handler.__new__(app.Handler)
        h.path = path
        raw = json.dumps(payload).encode()
        h.headers = {"Content-Length": str(len(raw))}
        h.rfile, h.wfile = io.BytesIO(raw), io.BytesIO()
        h.send_response = h.send_header = h.end_headers = Mock()
        h.do_POST()
        return json.loads(h.wfile.getvalue())

    def web(self, **kwargs):
        return self.route(payload=dict({"positive": "other", "char_mode": "a", "checkpoint_name": "xl"}, **kwargs))

    def loaded(self):
        return [n["inputs"]["lora_name"] for n in self.posts[-1].values() if "lora_name" in n["inputs"]]

    def blocked(self, result, *terms):
        for term in terms:
            self.assertIn(term, result["error"])
        self.assertFalse(self.posts)
        app.unload_ollama_vram.assert_not_called()

    def test_solo_and_legacy(self):
        self.assertEqual(self.web(second_char_mode="b")["prompt_id"], "job")
        self.assertEqual(self.loaded(), [self.files[0]])
        result = self.route(payload=dict(mode="a", quality="draft", checkpoint_name="anima"))
        self.assertIn("新/杉.pt", result["meta_badge"])
        self.assertEqual(self.loaded(), ["新/杉.pt"])
        self.assertEqual(self.cards["a"]["anima_lora_name"], "旧/杉.pt")
        self.assertEqual((len(self.gets), len(self.posts)), (1, 2))

    def test_duo_mcp(self):
        with patch.object(mcp, "_api_request", self.route):
            for ckpt, expected in [("xl", self.files[:2]), ("anima", [self.files[3], self.files[2]])]:
                result = mcp._handle_tool_call("studio_generate_image", dict(positive="2girls", mode="a",
                    second_char_mode="b", person_mode="duo_ff", checkpoint_name=ckpt))
                self.assertEqual(result.get("prompt_id"), "job", result)
                self.assertEqual(self.loaded(), expected)
        self.assertEqual(len(self.posts), 2)

    def test_missing_and_ambiguous(self):
        self.cards["a"]["lora_name"] = "杉.ckpt"
        self.blocked(self.web(), "主角 a", "杉.ckpt", "未找到")
        self.cards["b"]["anima_lora_name"] = "副.pt"
        with patch.object(mcp, "_api_request", self.route):
            result = mcp._handle_tool_call("studio_generate_image", dict(positive="2girls", mode="a",
                person_mode="duo_ff", second_char_mode="b", checkpoint_name="anima"))
        self.blocked(result, "副角 b", "A/副.pt", "B/副.pt")

    def test_optional_and_zero(self):
        self.options("LoraLoader", [])
        self.blocked(self.web(), "未找到")
        for args in [dict(style_id="zero"), dict(char_mode="general", positive="sky")]:
            self.assertIn("prompt_id", self.web(**args))
            self.assertEqual(self.loaded(), [])

    def test_checkpoint_names_do_not_select_anima_by_substring(self):
        names = ["Animagine-SDXL/base.safetensors", "animagine-xl-4.0-opt.safetensors",
                 "animals.safetensors", "anima-custom-full.safetensors"]
        self.options("CheckpointLoaderSimple", names)
        for name in names:
            result = self.web(checkpoint_name=name)
            self.assertIn("prompt_id", result, result)
            self.assertEqual(self.posts[-1]["1"]["class_type"], "CheckpointLoaderSimple")
            self.assertEqual(self.loaded(), [self.files[0]])
        self.assertFalse(app._is_anima_checkpoint("animagine-xl-4.0-opt.safetensors"))
        self.assertTrue(app._is_anima_checkpoint("DiT/anima-preview.safetensors"))

    def test_custom_binding_repair_target(self):
        self.cards["b"].update(label="乙", editable=True, anima_lora_name="副.pt", lora_name="丢失.pt")
        for checkpoint, field in [("xl", "lora_name"), ("anima", "anima_lora_name")]:
            result = self.web(person_mode="duo", second_char_mode="b", checkpoint_name=checkpoint)
            self.blocked(result, "副角 乙")
            self.assertEqual(result["repair"], {"id": "b", "field": field})
        self.cards["b"]["editable"] = False
        self.assertIsNone(self.web(person_mode="duo", second_char_mode="b")["repair"])

    def test_unconfigured_anima_dependencies_have_repair_hints(self):
        self.options("CLIPLoader", [])
        self.options("VAELoader", [])
        with patch.multiple(app, ANIMA_QWEN3_TE_NAME="", ANIMA_VAE_NAME=""):
            result = self.web(checkpoint_name="anima")
        self.blocked(result, "qwen_3_06b_base.safetensors", "qwen_image_vae.safetensors")
        self.assertNotIn("「」", result["error"])

    def test_node_and_loader(self):
        del self.info["KSampler"]
        self.options("VAELoader", [])
        self.blocked(self.web(checkpoint_name="anima"), "KSampler", "VAELoader", app.ANIMA_VAE_NAME)
        self.blocked(self.web(checkpoint_name="wrong"), "CheckpointLoaderSimple", "wrong")

    def test_comic_recovery_retry_and_guards(self):
        import studio_creator as lib
        base=dict(person_mode="duo_ff",char_mode="a",second_char_mode="b",positive="other",seed=12,
                  width=512,height=320,checkpoint_name="xl")
        self.web(**base)
        entry=lib.capture(base,self.posts[-1],12)
        root=app._creator_root()
        r=lib.change(root,"add",{"title":"first"},entry)
        def call(verb,p=None,**kw):
            args={"id":p["id"],"rev":p["rev"]} if p else {}
            return app._creator_action("comic/"+verb,dict(args,**kw))
        proj=call("new",recipe=r["id"])
        lib.change(root,"delete",r)
        a=call("edit",proj,title="manga",strategy="step",columns=1,
               panels=[dict(action="reading",caption="one"),dict(action="walking")])
        self.assertEqual([p["next_seed"] for p in a["panels"]],[12,13])
        b=call("start",a,index=0)
        with self.assertRaises(ValueError):
            call("start",a,index=0)
        with self.assertRaises(ValueError):
            call("start",b,index=1)
        self.assertEqual(len(self.posts),2)
        self.assertEqual(call("get",a)["panels"][0]["task"],"job")
        with patch.object(app,"comfy_check_status",return_value=dict(done=True,images=[dict(type="output",filename="comic.png")])):
            c=call("poll",b)
        self.assertEqual(c["panels"][0]["image"]["filename"],"comic.png")
        d=call("start",c,index=1)
        with patch.object(app,"comfy_check_status",return_value=dict(done=True,error="failed")):
            e=call("poll",d)
        self.assertEqual(e["panels"][1]["error"],"failed")
        self.assertTrue(e["panels"][0]["image"])
        f=call("start",e,index=1)
        self.assertEqual(f["panels"][1]["attempt"],2)
        g=call("detach",f)
        self.cards["a"]["trigger_token"]="changed"
        with self.assertRaisesRegex(ValueError,"角色卡"):
            call("start",g,index=1)
        self.assertEqual(len(self.posts),4)

    def test_comic_retouch_undo_and_base_lock(self):
        import studio_comics as comic
        import studio_creator as lib
        with tempfile.TemporaryDirectory() as tmp:
            recipe=lib.change(tmp,"add",{},dict(models=[{"kind":"CheckpointLoaderSimple"}],fingerprint="abc",
                request=dict(checkpoint_name="xl",char_mode="a",positive="pair",seed=12),warning=""))
            status=Mock()
            send=Mock(return_value={"prompt_id":"test","seed":12})
            def call(action, doc=None, **kw):
                if doc:
                    kw.update(id=doc["id"],rev=doc["rev"])
                return comic.dispatch(tmp,action,kw,lambda:self.cards,send,status)
            doc=call("new",recipe=recipe["id"])
            for n in range(2):
                opts=dict(index=0,regenerate=True)
                if n:
                    opts["repair"]=dict(refine="primary",weights=[1.2,1.2],repair={"filename":"wrong.png"})
                job=call("start",doc,**opts)
                status.return_value=dict(done=True,images=[dict(type="output",filename=str(n)+".png")])
                doc=call("poll",job)
            req=send.call_args[0][0]
            self.assertEqual(req["duo_layout"]["repair"]["filename"],"0.png")
            self.assertEqual(req["duo_layout"]["weights"],[None,None])
            self.assertTrue(req["expected_base_models"])
            for name in ["0.png","1.png"]:
                doc=call("undo",doc,index=0)
                self.assertEqual(doc["panels"][0]["image"]["filename"],name)
        self.assertIn("模型",self.web(expected_models=[])["error"])
        self.assertIn("模型",self.web(expected_base_models=[])["error"])
        self.assertFalse(self.posts)

    def test_anonymous_region_template(self):
        import studio_creator as lib
        data=dict(positive="private",char_mode="private",duo_layout=dict(
            boxes=[[0,0,50,98],[52,0,48,90]],refine="primary",weights=[0,.5],denoise=.52,
            references=[dict(filename="private.png"),None],repair=dict(filename="private2.png")))
        doc=lib.public_template(data)
        self.assertNotIn("private",json.dumps(doc))
        self.assertEqual(lib.import_template({"template":doc})["request"]["duo_layout"]["weights"],[0,.5])
        doc["settings"]["duo_layout"]["boxes"][0][0]=True
        with self.assertRaises(ValueError):
            lib.import_template({"template":doc})

    def test_readonly_workflow_inspection(self):
        call = lambda graph: app._creator_action("inspect", {"graph":graph})
        self.info["DualCLIPLoader"]={"input":{"required":{"clip_name1":[["a"]],"clip_name2":["COMBO",{"options":["b"]}]}}}
        doc = {"prompt":{
            "1":{"class_type":"DualCLIPLoader","inputs":{"clip_name1":"a","clip_name2":"b"}},
            "2":{"class_type":"LoraLoader","inputs":{"lora_name":"副.pt"}},
            "3":{"class_type":"LoraLoader","inputs":{"lora_name":"旧/杉.pt"}},
            "4":{"class_type":"UnknownXYZ","inputs":{}},
            "5":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"missing"}}
        }}
        d=call(doc)
        self.assertTrue(d["online"])
        self.assertEqual(d,call({"request":{}, "graph":doc["prompt"]}))
        self.assertIn("UnknownXYZ",[r["type"] for r in d["nodes"] if r["status"]=="missing"])
        self.assertEqual([r["status"] for r in d["dependencies"]], ["ok","ok","ambiguous","rename","missing"])
        self.assertEqual(len(self.gets),1)
        app._COMFY_CAPS_CACHE.clear()
        self.info=None
        d=call(doc)
        self.assertFalse(d["online"])
        self.assertEqual({r["status"] for r in d["dependencies"]}, {"unknown"})
        self.assertFalse(self.posts)
        app.unload_ollama_vram.assert_not_called()

    def test_readonly_canvas_subgraphs(self):
        graph={"nodes":[{"id":1,"type":"outer"},{"id":2,"type":"Note"}],
               "links":[[1,1,0,2,0,"MODEL"],{"id":2,"origin_id":1,"origin_slot":1,"target_id":2,"target_slot":1},
                        [3,1,0.4,2,0]],"definitions":{"subgraphs":[{"id":"outer","nodes":[
                   {"id":1,"type":"outer"},{"id":2,"type":"UNETLoader","widgets_values":["anima","default"]},
                   {"id":3,"type":"VAELoader","inputs":[{"name":"vae_name","link":3}],"widgets_values":["ignore"]}]}]}}
        result=app._creator_action("inspect",dict(graph=graph))
        self.assertEqual([d["status"] for d in result["dependencies"]],["ok","unknown"])
        self.assertTrue(any("循环" in n for n in result["notes"]))
        self.assertEqual(sum("整数" in n for n in result["notes"]),1)
        self.assertFalse(self.posts)

    def test_role_boxes_and_isolation(self):
        for name in ("SetLatentNoiseMask","ImageCompositeMasked"):
            self.info[name]={"input":{}}
        for model in ("xl", "anima"):
            with self.subTest(model=model):
                data = dict(boxes=[[43,5,55,88],[4,10,55,80]],weights=[.81,.49],refine="both")
                result=self.web(person_mode="duo_ff",second_char_mode="b",duo_layout=data,
                                width=512,height=320,checkpoint_name=model)
                self.assertNotIn("error",result)
                g=self.posts[-1]
                self.assertEqual(g["44"]["inputs"]["x"],220)
                self.assertEqual(g["43"]["inputs"]["operation"],"subtract")
                for j,mask in enumerate(("44","43")):
                    tag="fix"+str(j)
                    branch=g[tag+"lora"]["inputs"]
                    self.assertEqual(branch["strength_model"],data["weights"][j])
                    self.assertEqual(branch["lora_name"],g[("4","4b")[j]]["inputs"]["lora_name"])
                    self.assertEqual(branch["model"],["1",0])
                    self.assertEqual(g[tag+"pos"]["inputs"]["clip"],[tag+"lora",1])
                    self.assertEqual(g[tag+"out"]["inputs"]["mask"],[mask,0])
                self.assertEqual(g["26"]["inputs"]["images"],["fix1out",0])
                self.assertEqual(g["fix1mask"]["inputs"]["samples"],["fix0sample",0])

    def test_box_guards_and_zero(self):
        opts=dict(person_mode="duo_ff",second_char_mode="b")
        for cfg in [{"boxes":[[0,0,100,100],[0,0,50,50]]}, {"boxes":[[1,0,0,8],[30,0,10,20]]},
                    {"weights":[2,0]}, {"weights":[1,float("nan")]}, {"refine":"primary"}]:
            self.assertIn("error",self.web(**opts,duo_layout=cfg))
        self.assertFalse(self.posts)
        self.cards["a"]["lora_name"]="missing.pt"
        self.assertNotIn("error",self.web(**opts,duo_layout={"weights":[0,.6]}))
        self.assertEqual(self.loaded(),["A/副.pt"])
        self.assertEqual(self.posts[-1]["4"]["inputs"]["strength_model"],.6)

    def test_replay_and_private_template(self):
        import studio_creator as lib
        res = self.web(capture_recipe=True, seed=2026, width=512, height=320, person_mode="duo_ff",
                       second_char_mode="b", second_char_side="left", regional_pct=65)
        self.assertEqual(res["seed"], 2026)
        token = self.payloads[-1]["extra_data"]["extra_pnginfo"]["studio_recipe_id"]
        self.assertNotIn("positive", str(self.payloads[-1]["extra_data"]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.png"
            if not app.Image:
                self.skipTest("needs Pillow")
            from PIL.PngImagePlugin import PngInfo
            info = PngInfo()
            info.add_text("prompt", json.dumps(self.posts[-1]))
            info.add_text("studio_recipe_id", json.dumps(token))
            app.Image.new("RGB",(64,64)).save(path, pnginfo=info)
            with patch.object(app, "_get_effective_output_dir", return_value=tmp):
                key = app._creator_action("add", dict(filename=path.name, title="private", group="test"))
            row = lib.get(app._creator_root(), key["id"])
            self.assertTrue(row["cover"] and row["fingerprint"] and row["models"])
            payload = dict(row["request"], expected_graph=row["fingerprint"])
            self.assertEqual(self.web(**payload)["seed"], 2026)
            self.assertNotEqual(self.posts[0]["26"], self.posts[1]["26"])
            self.assertEqual(lib.fingerprint(self.posts[0]), lib.fingerprint(self.posts[1]))
            payload["positive"] = "changed"
            self.assertIn("暂停复现", self.web(**payload)["error"])
            self.assertEqual(len(self.posts), 2)
            doc = app._creator_action("export", key)
            self.assertEqual(doc["settings"]["person_mode"], "duo_ff")
            self.assertEqual(doc["settings"]["regional_pct"], 65)
            for k in ("private", "positive", "cover", "char_mode", "checkpoint_name", "lora", ".pt"):
                self.assertNotIn(k, json.dumps(doc))
            other = app._creator_action("import", dict(template=doc))
            app._creator_action("order", dict(key, before=other["id"]))
            self.assertEqual(app._creator_action("list", {})["items"][0]["id"], key["id"])
            app._creator_action("edit", dict(key, favorite=True, group="new"))
            with self.assertRaises(ValueError):
                app._creator_action("delete", key)
            app._creator_action("delete", other)
            doc["settings"]["init_image_path"] = "/tmp/private"
            with self.assertRaises(ValueError):
                app._creator_action("import", dict(template=doc))

    def test_offline_nested_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            ck, dm = Path(tmp)/"ck", Path(tmp)/"other"
            for path in [ck/"a"/"same.ckpt", ck/"b"/"same.ckpt", ck/".old"/"bad.pt", dm/"nested"/"Anima.SAFETENSORS"]:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            try:
                (ck/"cycle").symlink_to(ck, target_is_directory=True)
            except OSError:
                pass
            dirs = {"checkpoints": [str(ck),str(dm)], "diffusion_models": [str(dm)]}
            with patch.object(app, "_get_comfy_model_dirs", side_effect=dirs.get), patch.object(app, "_anima_aux_ready", return_value=True), patch.object(app, "_refresh_comfy_caps", side_effect=AssertionError):
                names = app._get_available_checkpoints(False)
                self.assertEqual(names, ["a/same.ckpt", "b/same.ckpt", "nested/Anima.SAFETENSORS"])
                (ck/"a"/"new.ckpt").touch()
                with patch.object(os, "scandir", side_effect=AssertionError):
                    self.assertEqual(names, app._get_available_checkpoints(False))
                app._reset_model_files()
                self.assertIn("a/new.ckpt", app._get_available_checkpoints(False))

    def test_offline_transport_feedback(self):
        with patch.object(app, "_urlopen_local", side_effect=app.urllib.error.URLError("refused")):
            result = self.web()
        self.assertIn("检查服务连接和队列", result["error"])
        self.assertNotIn("未找到", result["error"])

    def test_expired_and_offline(self):
        self.options("LoraLoader", [])
        self.blocked(self.web(), "未找到")
        app._COMFY_CAPS_CACHE["ts"] = 0
        self.info = None
        self.assertIn("prompt_id", self.web())
        self.assertEqual(self.loaded(), [self.cards["a"]["lora_name"]])
        self.assertEqual(len(self.gets), 2)

    def test_preset_trigger_and_png_identity(self):
        from types import SimpleNamespace
        for idx, key in enumerate(("a","b")):
            self.cards[key].update(is_preset_lib=True, trigger_token="shared_key",
                                   anima_lora_name=self.files[idx + 1])
        for key, path in zip(("a","b"),self.files[1:3]):
            for raw in ("coast", "shared_key, coast", "(shared_key:1.15), coast"):
                result=self.web(char_mode=key,positive=raw,checkpoint_name="anima")
                self.assertIn("prompt_id",result)
                graph=self.posts[-1]
                pos=graph["7"]["inputs"]["text"]
                self.assertEqual(pos.count("shared_key"),1)
                if raw.startswith("("):
                    self.assertIn("(shared_key:1.15)",pos)
                graph["orphan"]={"class_type":"LoraLoader","inputs":{"lora_name":"unused"}}
                png=SimpleNamespace(info={"prompt":json.dumps(graph)})
                with patch.object(app,"Image",SimpleNamespace(open=lambda _:png)):
                    meta=app.extract_comfy_png_meta(b"")
                self.assertEqual(meta["lora_names"],[path])
                self.assertEqual((meta["width"],meta["height"]),(832,1216))
        self.cards["b"]["trigger_token"]="second_key"
        self.web(positive="2girls, coast",checkpoint_name="anima",person_mode="duo",second_char_mode="b")
        graph=self.posts[-1]
        for node, mine, other in (("45","shared_key","second_key"),("46","second_key","shared_key")):
            text=graph[node]["inputs"]["text"]
            self.assertEqual(text.count(mine),1)
            self.assertNotIn(other,text)
        self.web(positive="coast",checkpoint_name="xl")
        self.assertNotIn("shared_key",self.posts[-1]["7"]["inputs"]["text"])
        self.cards["a"]["anima_lora_name"]=""
        self.web(positive="coast",checkpoint_name="anima")
        self.assertNotIn("shared_key",self.posts[-1]["7"]["inputs"]["text"])

    def test_png_model_chain_order_and_cycles(self):
        graph = {"a": {"class_type":"LoraLoader", "inputs":{"model":["b",0], "lora_name":"last"}},
                 "b": {"class_type":"LoraLoaderModelOnly","inputs":{"model":["c",0],"lora_name":"first"}},
                 "c": {"class_type":"LoraLoader","inputs":{"model":["a",0],"strength_model":0,"lora_name":"zero"}}}
        self.assertEqual(app._png_model_loras(graph,["a",0]),["first","last"])
        self.assertEqual(app._png_model_loras(graph,["missing",0]),[])

    def test_preset_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app, "CHAR_LIB_PATH", str(Path(tmp)/"cards.json")):
            item = app.add_char_preset("custom", "Test", "blue eyes", "xl.pt", anima_lora_name="杉.pt", trigger_token="unit_key")["item"]
            cid = item["id"]
            app.update_char_preset(cid, lora_name="new.pt")
            self.assertEqual(app._get_char_preset_map()[cid]["anima_lora_name"], "杉.pt")
            self.assertEqual(app._get_char_preset_map()[cid]["trigger_token"], "unit_key")
            app.update_char_preset(cid, trigger_token="")
            self.assertEqual(app._get_char_preset_map()[cid]["trigger_token"], "")
            self.assertIn("prompt_id", self.web(char_mode=cid, checkpoint_name="anima"))
            self.assertEqual(self.loaded(), ["新/杉.pt"])
            app.update_char_preset(cid, anima_lora_name="")
            self.assertEqual(app._get_char_preset_map()[cid]["anima_lora_name"], "")

    def test_quality_and_current_graph_only(self):
        del self.info["ImageScaleBy"]
        self.blocked(self.route(payload=dict(mode="a", quality="2k", checkpoint_name="xl")), "ImageScaleBy")
        self.assertIn("prompt_id", self.web())
        self.assertEqual(len(self.posts), 1)

    def test_unknown_and_server_error(self):
        self.info = {"error": "temporarily unavailable"}
        def reject(req, timeout):
            if isinstance(req, str):
                return self.request(req, timeout)
            self.posts.append(json.loads(req.data)["prompt"])
            raise app.urllib.error.HTTPError(req.full_url, 400, "bad", {},
                io.BytesIO(b'{"error":{"message":"invalid workflow"}}'))
        with patch.object(app, "_urlopen_local", reject):
            result = self.web()
        self.assertIn("invalid workflow", result["error"])
        self.assertEqual(len(self.posts), 1)

    def test_combo_and_alias_dedup(self):
        self.info["LoraLoader"]["input"]["required"]["lora_name"] = ["COMBO", {"options": self.files}]
        self.cards["b"]["lora_name"] = "Café.safetensors"
        self.assertIn("prompt_id", self.web(person_mode="duo", second_char_mode="b"))
        self.assertEqual(self.loaded(), [self.files[0]])
        self.assertEqual(set(app.list_local_loras()), set(self.files))
        self.assertEqual(len(self.gets), 1)

    def test_concurrent_state_patches(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "state.json"
            with patch.object(app, "STUDIO_STATE_PATH", str(target)):
                fields = {"regionalAxis": "tb", "regionalPct": 30, "secondCharSide": "left",
                          "dualRegionalSplit": True, "currentPrompt": "girl at top", "versionStack": ["v1"]}
                with ThreadPoolExecutor(max_workers=6) as pool:
                    list(pool.map(app._patch_studio_state, [{k: v} for k, v in fields.items()]))
                self.assertEqual(json.loads(target.read_text()), fields)
                target.write_text("{")
                with self.assertRaises(ValueError):
                    app._patch_studio_state({"regionalPct": 50})
                self.assertEqual(target.read_text(), "{")

    def test_mcp_character_fields(self):
        for tool in mcp.TOOLS:
            if tool["name"] in ("studio_add_character", "studio_update_asset"):
                self.assertIn("anima_lora_name", tool["inputSchema"]["properties"])
                self.assertIn("trigger_token", tool["inputSchema"]["properties"])
        with patch.object(mcp, "_api_request") as api:
            mcp._handle_tool_call("studio_add_character", {"name": "A", "tags": "test",
                "lora_name": "xl.pt", "anima_lora_name": "anima.pt"})
            body = api.call_args.args[2]
            self.assertEqual(body["anima_lora_name"], "anima.pt")
            api.return_value = {"core_characters": [body], "lib": {"categories": [{"items": [body]}]}}
            listed = mcp._handle_tool_call("studio_list_assets", {"kind": "characters"})
            self.assertEqual([x["anima_lora_name"] for x in listed["items"]], ["anima.pt", "anima.pt"])

    def test_anima_layer_compatibility(self):
        def weights(path, keys):
            path.parent.mkdir(parents=True, exist_ok=True)
            header = json.dumps(dict.fromkeys(keys, {})).encode()
            path.write_bytes(len(header).to_bytes(8, "little") + header)

        ckpt = "anima-preview.safetensors"
        lora = "A/长发.safetensors"
        self.options("UNETLoader", [ckpt])
        self.options("LoraLoader", [lora])
        self.cards["a"].update(anima_lora_name=lora, editable=True)
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(app, COMFY_ROOT=tmp,
                COMFY_DATA_ROOT=tmp, COMFY_URL="http://127.0.0.1:18318"):
            base = Path(tmp) / "models/diffusion_models" / ckpt
            adapter = Path(tmp) / "models/loras" / lora
            weights(base, [f"net.blocks.{i}.mlp.layer1.weight" for i in range(28)] +
                    ["net.llm_adapter.blocks.39.mlp.0.weight"])
            weights(adapter, ["lora_unet_blocks_39_mlp_layer1.lora_up.weight"])
            result = self.web(checkpoint_name=ckpt)
            self.blocked(result, "40", "28", ckpt, lora)
            self.assertEqual(result["repair"]["field"], "anima_lora_name")
            misses = app._anima_blocks.cache_info().misses
            self.blocked(self.web(checkpoint_name=ckpt), "40")
            self.assertEqual(app._anima_blocks.cache_info().misses, misses)
            weights(base, [f"net.blocks.{i}.mlp.layer1.weight" for i in range(40)])
            with patch.object(app, "_HEALTH_CACHE", {"data": {"comfy_version": "0.28.0", "comfy_url": app.COMFY_URL}}):
                result = self.web(checkpoint_name=ckpt)
                self.assertIn("prompt_id", result)
                self.assertIn("0.28.0", result["warnings"][0])
            adapter.write_bytes(b"unknown")
            self.assertIn("prompt_id", self.web(checkpoint_name=ckpt))
            with patch.object(app, "COMFY_URL", "http://remote.invalid"):
                with patch.object(app, "_anima_blocks") as inspect:
                    self.assertIn("prompt_id", self.web(checkpoint_name=ckpt))
                    inspect.assert_not_called()

    def test_anima_text_encoder_chain(self):
        result = self.web(positive="2girls", checkpoint_name="anima", person_mode="duo", second_char_mode="b")
        self.assertIn("prompt_id", result)
        graph = self.posts[-1]
        self.assertEqual(graph["4"]["class_type"], "LoraLoader")
        self.assertEqual(graph["4"]["inputs"]["clip"], ["2", 0])
        self.assertEqual(graph["4b"]["inputs"]["clip"], ["4", 1])
        self.assertEqual(graph["4b"]["inputs"]["strength_clip"], .64)
        for node in ("7", "8", "45", "46", "49bp", "49bn"):
            self.assertEqual(graph[node]["inputs"]["clip"], ["4b", 1])
        del self.info["LoraLoader"]
        app._refresh_comfy_caps(force=True)
        result = self.web(checkpoint_name="anima")
        self.assertEqual(self.posts[-1]["4"]["class_type"], "LoraLoaderModelOnly")
        self.assertEqual(self.posts[-1]["7"]["inputs"]["clip"], ["2", 0])
        self.assertIn("文本编码器", result["warnings"][-1])

    def test_split_geometry(self):
        for ckpt in ("xl", "anima"):
            for w, h in ((832, 1216), (1216, 832)):
                for axis in ("lr", "tb"):
                    for side in ("left", "right", "front", "back"):
                        for pct in (30, 50, 70, -1, 101):
                            result = self.web(positive="2girls", person_mode="duo_ff", second_char_mode="b",
                                second_char_side=side, regional_pct=pct, regional_axis=axis,
                                checkpoint_name=ckpt, width=w, height=h)
                            self.assertIn("prompt_id", result, result)
                            graph = self.posts[-1]
                            size, edge = ("width", "right") if axis == "lr" else ("height", "bottom")
                            span = graph["42"]["inputs"][size]
                            self.assertEqual(span, w if axis == "lr" else h)
                            feather = graph["41"]["inputs"][edge]
                            length = graph["40"]["inputs"][size]
                            self.assertTrue(0 < feather < length < span)
                            self.assertEqual(length - feather // 2, span * min(90, max(10, pct)) // 100)
                            self.assertEqual(graph["44"]["inputs"]["mask"], ["43", 0])
                            first = graph["45"]["inputs"]["text"]
                            self.assertIn("at top" if axis == "tb" else "on left", first)
                            self.assertIn("red eyes" if side in ("left", "back") else "blue eyes", first)

    def test_split_mcp(self):
        with patch.object(mcp, "_api_request", self.route):
            result = mcp._handle_tool_call("studio_generate_image", dict(positive="2girls", mode="a",
                person_mode="duo", second_char_mode="b", second_char_side="left", checkpoint_name="xl",
                regional_axis="tb", regional_pct=30))
        self.assertIn("prompt_id", result, result)
        self.assertIn("副上/主下", result["meta_badge"])
        self.assertIn("上 30%", result["meta_badge"])

    def test_mcp_box_weights(self):
        with patch.object(mcp, "_api_request", self.route):
            result=mcp._handle_tool_call("studio_generate_image",dict(positive="2girls", mode="a",
                person_mode="duo",second_char_mode="b",checkpoint_name="anima",width=512,height=320,
                duo_layout=dict(boxes=[[2,6,45,85],[54,4,44,90]],weights=[.6,.7])))
        self.assertIn("自由框",result["meta_badge"])
        self.assertEqual(self.posts[-1]["4b"]["inputs"]["strength_clip"],.7)
        self.assertEqual(self.posts[-1]["43"]["inputs"]["x"],10)

    def test_split_legacy(self):
        args = dict(positive="2girls", person_mode="duo_ff", second_char_mode="b", second_char_side="front")
        self.web(**args)
        self.assertEqual(self.posts[-1]["40"]["inputs"]["width"], 416 + 133 // 2)
        self.web(**args, regional_split=False)
        self.assertNotIn("40", self.posts[-1])
        self.assertEqual(app._split_percent(float("nan")), 50)

    def gallery_fixture(self, model="RealESRGAN_x4plus_anime_6B.pth"):
        if not app.Image:
            self.skipTest("Gallery tests require Pillow")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "画廊").mkdir()
        path = root / "画廊" / "原图.png"
        app.Image.new("RGB", (37, 51), "red").save(path)
        self.info.update({name: {"input": {}} for name in
            ("LoadImage", "UpscaleModelLoader", "ImageUpscaleWithModel")})
        self.options("UpscaleModelLoader", ["folder/" + model])
        mocks = patch.multiple(app, COMFY_OUTPUT_DIR=str(root), ANIMA_UPSCALE_NAME=model,
                               COMFY_URL="http://127.0.0.1:8188")
        mocks.start()
        self.addCleanup(mocks.stop)
        return path

    def upscale(self, **args):
        return self.route(path="/api/gallery/upscale", payload=dict(
            {"filename": "原图.png", "subfolder": "画廊"}, **args))

    def meta(self, filename):
        h = app.Handler.__new__(app.Handler)
        h.path = "/api/gallery/meta?" + app.urllib.parse.urlencode(dict(filename=filename, subfolder="画廊"))
        h.wfile = io.BytesIO()
        h.send_response = h.send_header = h.end_headers = Mock()
        h.do_GET()
        return json.loads(h.wfile.getvalue())

    def test_gallery_source_and_payload(self):
        path = self.gallery_fixture()
        before = path.read_bytes()
        self.assertEqual(self.meta(path.name)["upscale_size"], [74, 102])
        result = self.upscale()
        self.assertEqual(result.get("prompt_id"), "job", result)
        self.assertEqual(len(self.posts), 1)
        graph = self.posts[0]
        self.assertEqual(graph["1"]["inputs"]["image"], "画廊/原图.png [output]")
        self.assertEqual(graph["22"]["inputs"]["scale_by"], .5)
        self.assertEqual(graph["26"]["inputs"]["images"], ["22", 0])
        self.assertTrue(graph["26"]["inputs"]["filename_prefix"].startswith("Studio_2x_"))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(len(self.gets), 1)
        from PIL.PngImagePlugin import PngInfo
        metadata = PngInfo()
        for key, value in self.payloads[0]["extra_data"]["extra_pnginfo"].items():
            metadata.add_text(key, json.dumps(value))
        app.Image.new("RGB", (74, 102)).save(path.with_name("new.png"), pnginfo=metadata)
        self.assertEqual(self.meta("new.png")["upscale_source"], "画廊/原图.png")

    def test_gallery_model_and_retry(self):
        path = self.gallery_fixture("2x-Anime.pth")
        del self.info["ImageUpscaleWithModel"]
        self.assertFalse(self.meta(path.name).get("can_upscale"))
        self.blocked(self.upscale(), "放大模型")
        self.info["ImageUpscaleWithModel"] = {"input": {}}
        del self.info["ImageScaleBy"]
        app._refresh_comfy_caps(force=True)
        self.assertIn("prompt_id", self.upscale())
        self.assertNotIn("22", self.posts[0])
        self.assertEqual(self.posts[0]["26"]["inputs"]["images"], ["21", 0])

    def test_gallery_reject_bad_sources(self):
        path = self.gallery_fixture()
        self.blocked(self.upscale(filename="../原图.png"), "画廊")
        self.blocked(self.upscale(subfolder="../"), "禁止操作")
        self.blocked(self.upscale(filename="movie.mp4"), "PNG")
        app.Image.new("RGB", (20, 20)).save(path, save_all=True,
            append_images=[app.Image.new("RGB", (20, 20), "blue")], duration=100)
        self.assertFalse(self.meta(path.name).get("can_upscale"))
        self.blocked(self.upscale(), "单帧")

    def test_gallery_unsupported_model(self):
        path = self.gallery_fixture("8x-model.pth")
        self.assertFalse(self.meta(path.name).get("can_upscale"))
        self.blocked(self.upscale(), "放大模型")

    def test_collision(self):
        choices = ["X/a.pt", "x/A.pt"]
        self.assertEqual(app._resolve_model_name(choices[0], choices, "主角"), choices[0])
        with self.assertRaisesRegex(ValueError, "重名"):
            app._resolve_model_name("X/A.pt", choices, "主角")


if __name__ == "__main__":
    if sys.argv[1:] != ["--isolated"] or Path(__file__).parent.name == "scripts":
        sys.exit(isolated_run())
    sys.path.insert(0, os.getcwd())
    import Qwen_Prompt_Helper as app
    import studio_mcp as mcp
    unittest.main(argv=[sys.argv[0]])
