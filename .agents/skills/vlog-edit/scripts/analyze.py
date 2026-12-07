"""Run upstream MCP analysis using the calling agent for model sampling."""
import argparse
import asyncio
import base64
import json
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from langchain_core.messages import AIMessage
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from open_storyline.mcp.sampling_handler import make_sampling_callback


class AgentSampler:
    model = "calling-agent"

    def __init__(self, run):
        self.run = run
        self.count = 0

    def bind(self, **options):
        return self

    async def ainvoke(self, messages):
        self.count += 1
        folder = self.run / f"request-{self.count:03}"
        folder.mkdir()
        prompt = []
        for message in messages:
            blocks = message.content if isinstance(message.content, list) else [message.content]
            for block in blocks:
                if isinstance(block, dict) and block.get("type") == "image_url":
                    data = block["image_url"]["url"].split(",", 1)[1]
                    image = folder / f"frame-{len(prompt):03}.jpg"
                    image.write_bytes(base64.b64decode(data))
                    prompt.append(image.name)
                else:
                    prompt.append(block.get("text", "") if isinstance(block, dict) else block)
        (folder / "prompt.txt").write_text("\n\n".join(prompt), encoding="utf-8")
        print(f"Answer {folder} in reply.json", flush=True)
        async with asyncio.timeout(1800):
            while not (folder / "reply.json").exists():
                await asyncio.sleep(0.5)
        reply = json.loads((folder / "reply.json").read_text(encoding="utf-8"))
        return AIMessage(content=reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))


async def analyze(job, run, url, retry_asr):
    files = sorted(p for p in (job / "media").rglob("*")
                   if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv"})
    if not files:
        raise ValueError("No footage in media/")
    brief = (job / "brief.txt").read_text(encoding="utf-8")
    if retry_asr:
        loaded = json.loads((run / "load_media.json").read_text(encoding="utf-8"))
        if {Path(item["path"]).resolve() for item in loaded["media"]} != set(files):
            raise ValueError("Originals differ from the recorded session")
        session_id = (run / "session.txt").read_text(encoding="ascii")
    else:
        run.mkdir(parents=True, exist_ok=False)
        session_id = uuid4().hex
        (run / "session.txt").write_text(session_id, encoding="ascii")
    sampler = AgentSampler(run)
    print(f"Session {session_id}", flush=True)
    headers = {"X-Storyline-Session-Id": session_id}
    async with streamablehttp_client(url, headers=headers, sse_read_timeout=timedelta(hours=1)) as (read, write, _):
        async with ClientSession(read, write, sampling_callback=make_sampling_callback(sampler, sampler)) as client:
            await client.initialize()

            async def call(name, **args):
                res = await client.call_tool(name, dict(args, mode="auto", lang="zh", artifact_id=name),
                                             read_timeout_seconds=timedelta(hours=1))
                if res.isError:
                    raise RuntimeError(f"{name}: {res.content}")
                data = res.structuredContent or json.loads(res.content[0].text)
                if data.get("isError"):
                    raise RuntimeError(f"{name}: {data}")
                value = data["tool_excute_result"]
                (run / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
                print(name, flush=True)
                return value

            if retry_asr:
                shots = json.loads((run / "split_shots.json").read_text(encoding="utf-8"))
                await call("local_asr", split_shots=shots)
                return
            media = await call("load_media", inputs=[{"path": str(p)} for p in files])
            shots = await call("split_shots", load_media=media)
            captions = await call("understand_clips", split_shots=shots, load_media=media)
            for clip in captions["clip_captions"]:
                description = clip.get("caption", "").strip()
                if not description or description.startswith("Error:") or clip.get("aes_score") == -1:
                    raise RuntimeError(f"Visual sampling failed for {clip['clip_id']}: {description}")
            selected = await call("filter_clips", split_shots=shots, understand_clips=captions, user_request=brief)
            await call("group_clips", filter_clips=selected, user_request=brief)
            await call("select_bgm", user_request=brief)
            await call("local_asr", split_shots=shots)



def serve(port, music):
    from open_storyline.config import default_config_path, load_settings
    from open_storyline.mcp.server import create_server

    cfg = load_settings(default_config_path())
    cfg.local_mcp_server.available_nodes = [
        "LoadMediaNode", "SplitShotsNode", "UnderstandClipsNode", "FilterClipsNode",
        "GroupClipsNode", "SelectBGMNode", "LocalASRNode",
    ]
    cfg.local_mcp_server.json_response = False
    with TemporaryDirectory() as catalog:
        if music:
            track = music.resolve(strict=True)
            cfg.project.bgm_dir = Path(catalog)
            entry = {"id": "brief-music", "name": track.stem, "path": str(track),
                     "description": f"本次指定配乐 {track.stem}"}
            (Path(catalog) / "meta.json").write_text(json.dumps([entry]), encoding="utf-8")
        server = create_server(cfg)
        server.settings.host = "127.0.0.1"
        server.settings.port = port
        server.run(transport="streamable-http")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    server = modes.add_parser("serve")
    server.add_argument("--music", type=Path, help="Use the track specified by the brief")
    server.add_argument("--port", type=int, default=8001)
    client = modes.add_parser("run")
    client.add_argument("job", type=Path)
    client.add_argument("run", type=Path, help="New scratch directory for requests and raw results")
    client.add_argument("--retry-asr", action="store_true", help="Reuse the split shots from this existing session")
    client.add_argument("--url", default="http://127.0.0.1:8001/mcp")
    args = parser.parse_args()
    if args.command == "serve":
        serve(args.port, args.music)
    else:
        asyncio.run(analyze(args.job.resolve(), args.run.resolve(), args.url, args.retry_asr))
