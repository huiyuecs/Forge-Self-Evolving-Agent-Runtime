from __future__ import annotations

import base64
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from forge_runtime.engine.agent import Agent
from forge_runtime.engine.eval_agent import EVAL_TOOLS, EvaluationAgent, calculate, public_url
from forge_runtime.engine.eval_folding import load_cases, preflight, summarize_benchmark
from forge_runtime.engine.eval_media import AttachmentProcessor, image_content
from PIL import Image

from forge_runtime.engine.tools import tool_definitions


class AttachmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def prepare(self, path):
        return AttachmentProcessor(self.root / "work").prepare([str(path)])

    def test_real_image_pixels_reach_both_provider_formats(self):
        path = self.root / "diagram.png"
        Image.new("RGB", (20, 10), "blue").save(path)
        openai = image_content(path, use_openai=True)
        anthropic = image_content(path, use_openai=False)
        self.assertEqual(openai["type"], "image_url")
        self.assertEqual(anthropic["type"], "image")
        self.assertTrue(base64.b64decode(anthropic["source"]["data"]).startswith(b"\x89PNG"))
        self.assertEqual(openai["image_url"]["url"].split(",", 1)[1], anthropic["source"]["data"])

    def test_pdf_exposes_text_and_scanned_page_pixels(self):
        import pymupdf
        source = self.root / "document.pdf"
        document = pymupdf.open()
        document.new_page().insert_text((30, 40), "Revenue 123")
        scanned = document.new_page()
        raster = self.root / "scan.png"
        Image.new("RGB", (30, 30), "red").save(raster)
        scanned.insert_image(scanned.rect, filename=str(raster))
        document.save(source)
        document.close()
        prepared = self.prepare(source)
        self.assertEqual(len(prepared.images), 2)
        text = next(Path(path) for path in prepared.files if path.endswith(".extracted.txt"))
        self.assertIn("Revenue 123", text.read_text())
        self.assertIn("Page 2", text.read_text())

    def test_excel_keeps_sheets_coordinates_and_formulas_without_execution(self):
        from openpyxl import Workbook
        path = self.root / "book.xlsx"
        workbook = Workbook()
        workbook.active["A1"] = "Revenue"
        workbook.active["B2"] = "=SUM(2,3)"
        hidden = workbook.create_sheet("hidden")
        hidden.sheet_state = "hidden"
        hidden["A1"] = 123
        workbook.save(path)
        prepared = self.prepare(path)
        text = Path(prepared.files[-1]).read_text()
        self.assertIn("B2", text)
        self.assertIn("=SUM(2,3)", text)
        self.assertIn('"state": "hidden"', text)

    def test_word_and_slide_tables_are_available(self):
        from docx import Document
        from pptx import Presentation
        from pptx.util import Inches
        word = self.root / "word.docx"
        document = Document()
        document.add_paragraph("Question evidence")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "name"
        table.cell(0, 1).text = "BLUE"
        document.save(word)
        slide_file = self.root / "slides.pptx"
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1)).text = "Slide evidence"
        presentation.save(slide_file)
        prepared = AttachmentProcessor(self.root / "work").prepare([str(word), str(slide_file)])
        extracted = "\n".join(Path(path).read_text() for path in prepared.files if path.endswith(".extracted.txt"))
        self.assertIn('["name", "BLUE"]', extracted)
        self.assertIn("Slide evidence", extracted)

    def test_zip_members_are_parsed_and_traversal_is_rejected(self):
        valid = self.root / "inputs.zip"
        with zipfile.ZipFile(valid, "w") as archive:
            archive.writestr("nested/data.csv", "name,value\nBLUE,42\n")
        prepared = self.prepare(valid)
        self.assertTrue(any("data.csv.extracted.txt" in name for name in prepared.files))
        unsafe = self.root / "unsafe.zip"
        with zipfile.ZipFile(unsafe, "w") as archive:
            archive.writestr("../escape.txt", "not allowed")
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            AttachmentProcessor(self.root / "other").prepare([str(unsafe)])
        self.assertFalse((self.root / "escape.txt").exists())

    def test_hle_loader_uses_question_image_and_never_rationale(self):
        directory = self.root / "HLE"
        (directory / "images").mkdir(parents=True)
        Image.new("RGB", (2, 2), "blue").save(directory / "images" / "question.png")
        source = directory / "all.json"
        source.write_text(json.dumps([{"id": "one", "question": "What color?", "answer": "BLUE",
            "image": "question.png", "rationale_image": "SECRET.png", "rationale": "SECRET SOLUTION", "problem_type": "mm"}]))
        cases = load_cases(source)
        self.assertNotIn("SECRET", json.dumps(cases))
        self.assertEqual(len(cases[0]["input_paths"]), 1)
        self.assertEqual(preflight(cases)["failures"], [])

    def test_full_denominator_counts_failed_and_unattempted_questions(self):
        cases = [{"task_id": name, "dataset": "GAIA"} for name in ["one", "two", "three"]]
        rows = [{"task_id": "one", "condition": "fold_on", "status": "completed", "correct": True},
                {"task_id": "two", "condition": "fold_on", "status": "timeout", "correct": False}]
        result = summarize_benchmark(rows, cases, ["fold_on"])["datasets"]["GAIA"]["fold_on"]
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["pending"], 1)
        self.assertAlmostEqual(result["pass_at_1"], 1/3)

    def test_calculation_is_numeric_and_cannot_execute_code(self):
        self.assertEqual(calculate("comb(5, 2) + sqrt(16)"), 14)
        with self.assertRaises(ValueError):
            calculate("__import__('os').system('echo not-allowed')")
        with self.assertRaises(ValueError):
            calculate("10 ** 1000000")

    def test_web_fetch_rejects_private_networks(self):
        with self.assertRaises(ValueError):
            public_url("file:///etc/passwd")
        with self.assertRaises(ValueError):
            public_url("http://127.0.0.1/")


class NativeImageTests(unittest.IsolatedAsyncioTestCase):
    async def test_openai_and_anthropic_messages_keep_visual_blocks(self):
        for protocol in ("openai", "anthropic"):
            agent = Agent(model="test", api_protocol=protocol, api_key="fake",
                api_base="http://example.invalid/v1" if protocol == "openai" else None,
                custom_system_prompt="test", custom_tools=[], is_sub_agent=True,
                enable_mcp=False, enable_memory_prefetch=False, enable_online_evolution=False, enable_folding=False)
            if protocol == "openai":
                block = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
                agent._call_openai_stream = AsyncMock(return_value={"choices": [{"message": {"role": "assistant", "content": "BLUE"}, "finish_reason": "stop"}]})
            else:
                block = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "AAAA"}}
                agent._call_anthropic_stream = AsyncMock(return_value=SimpleNamespace(
                    content=[SimpleNamespace(type="text", text="BLUE")], stop_reason="end_turn",
                    usage=SimpleNamespace(input_tokens=1, output_tokens=1)))
            await agent.run_once("What color?", images=[block])
            messages = agent._openai_messages if protocol == "openai" else agent._anthropic_messages
            user = next(message for message in messages if message["role"] == "user")
            self.assertEqual(user["content"][1], block)
            await agent.aclose()

    async def test_vision_token_estimate_does_not_count_base64_as_text(self):
        agent = Agent(api_base="http://example.invalid/v1", api_key="fake", custom_system_prompt="test", custom_tools=[])
        agent._openai_messages.append({"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 1_000_000}}]})
        self.assertLess(agent._context_request_bytes(), 20000)
        await agent.aclose()

    async def test_evaluation_tools_cannot_read_answer_file_outside_workspace(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            workspace = root / "work"
            workspace.mkdir()
            secret = root / "answers.json"
            secret.write_text("SHOULD NOT BE READ")
            agent = EvaluationAgent(workspace_root=workspace, api_base="http://example.invalid/v1", api_key="fake",
                custom_system_prompt="test", custom_tools=[tool for tool in tool_definitions if tool["name"] == "read_file"] + EVAL_TOOLS,
                is_sub_agent=True, enable_memory_prefetch=False, enable_online_evolution=False, enable_mcp=False)
            with self.assertRaisesRegex(ValueError, "workspace"):
                await agent._execute_tool_call("read_file", {"file_path": str(secret)})
            await agent.aclose()


class ResumeTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_never_reissues_completed_attempts_and_checks_manifest(self):
        import hashlib
        import io
        from contextlib import redirect_stdout

        from forge_runtime.engine.eval_folding import main_async, parse_args
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            source = root / "cases.jsonl"
            source.write_text(json.dumps({"id": "one", "prompt": "Question", "answer": "BLUE"}) + "\n")
            with patch("sys.argv", ["eval", "--cases", str(source), "--output", str(root / "run"), "--model", "fake", "--conditions", "fold_on"]):
                args = parse_args()
            calls = []
            async def fake(case, condition, **kwargs):
                calls.append((case["task_id"], condition))
                directory = kwargs["output_dir"] / ("case-" + hashlib.sha256(case["task_id"].encode()).hexdigest()[:16]) / condition
                directory.mkdir(parents=True)
                row = {"task_id": case["task_id"], "condition": condition, "status": "completed", "correct": True,
                    "fold_count": 0, "scoring": {"review_required": False}, "answer_marker_found": True,
                    "capabilities_verified": True, "estimated_cost_usd": 0.01}
                (directory / "result.json").write_text(json.dumps(row))
                return row
            with patch("forge_runtime.engine.eval_folding._load_env_file"), patch("forge_runtime.engine.eval_folding._resolve_api_config", return_value=("http://example.test/v1", "fake", True)), patch("forge_runtime.engine.eval_folding._run_case", side_effect=fake), redirect_stdout(io.StringIO()):
                await main_async(args)
                args.resume = True
                await main_async(args)
                self.assertEqual(len(calls), 1)
                summary = json.loads((root / "run" / "summary.json").read_text())
                self.assertEqual(summary["overall"]["fold_on"]["attempted"], 1)
                source.write_text(source.read_text().replace("Question", "Changed"))
                with self.assertRaisesRegex(ValueError, "mismatch"):
                    await main_async(args)


class ExternalToolContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def agent(self):
        return EvaluationAgent(workspace_root=self.root, api_base="http://example.invalid/v1", api_key="fake",
            custom_system_prompt="test", custom_tools=EVAL_TOOLS, is_sub_agent=True,
            enable_memory_prefetch=False, enable_mcp=False, enable_online_evolution=False)

    async def test_search_supports_local_backend_without_forwarding_other_provider_key(self):
        import httpx
        def handle(request):
            self.assertEqual(request.url.params["format"], "json")
            self.assertNotIn("authorization", request.headers)
            return httpx.Response(200, json={"results": [{"title": "Source", "url": "https://example.com"}]})
        client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        agent = self.agent()
        with patch.dict("os.environ", {"FORGE_SEARCH_URL": "http://localhost:8080/search", "TAVILY_API_KEY": "do-not-forward"}), patch.object(httpx, "AsyncClient", return_value=client):
            results = json.loads(await agent._search("query"))
            self.assertEqual(len(results["untrusted_search_results"]), 1)
        await agent.aclose()

    async def test_audio_is_transcribed_once_then_read_from_local_cache(self):
        path = self.root / "audio.mp3"
        path.write_bytes(b"audio fixture; no real API call")
        client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=AsyncMock(return_value=SimpleNamespace(text="spoken evidence")))))
        context = AsyncMock()
        context.__aenter__.return_value = client
        agent = self.agent()
        with patch.dict("os.environ", {"FORGE_AUDIO_API_KEY": "fake", "FORGE_AUDIO_MODEL": "test"}), patch("openai.AsyncOpenAI", return_value=context):
            self.assertEqual(await agent._transcribe(path), "spoken evidence")
            self.assertEqual(await agent._transcribe(path), "spoken evidence")
        self.assertEqual(client.audio.transcriptions.create.await_count, 1)
        await agent.aclose()

    async def test_web_redirect_is_rechecked_before_private_fetch(self):
        import httpx
        seen = []
        def handle(request):
            seen.append(str(request.url))
            return httpx.Response(302, headers={"location": "http://127.0.0.1/private"})
        def validate(url):
            if "127.0.0.1" in url:
                raise ValueError("private network")
            return url
        client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        agent = self.agent()
        with patch.object(httpx, "AsyncClient", return_value=client), patch("forge_runtime.engine.eval_agent.public_url", side_effect=validate):
            with self.assertRaisesRegex(ValueError, "private"):
                await agent._fetch("https://example.com/start")
        self.assertEqual(len(seen), 1)
        await agent.aclose()


if __name__ == "__main__":
    unittest.main()
