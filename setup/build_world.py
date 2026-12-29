"""Build a custom world from its one config file (configs/worlds/<name>.yaml): a copy of the /save-all client jar
(MineRL 1.0.2, MC 1.16.5, setup/build_saveall_jar.py) whose built-in vanilla data is changed by the world's rules.
Everything is written here from scratch on vanilla 1.16.5 data formats (loot tables, recipes, functions, pack_format 6).

Deterministic: entries keep the source order and timestamps, new entries get the jar's own fixed timestamp, JSON is
dumped with sorted keys; the same config and source jar give the same bytes. `--repro` builds twice and compares.

Rule kinds (config `rules:` list):
  loot_condition   {blocks, light_min | daytime: [min, max] | dry: true | tool_fresh: {tool: durability left} |
                   deep_tool: {below: y, tools} | near_tag: {tag, r}}: the block
                   gives nothing unless the condition holds (tool_fresh with worn_look: true also draws a tool past its
                   limit rusty, by a damage override on the client's item model)
  loot_tool_swap   {blocks: {block: item}, tools, count}: without one of `tools` the block gives `count` of its item instead
  loot_below_swap  {blocks, below_tag, item, count}: if the block below is in `below_tag`, it gives `count` of `item` instead
  loot_near_swap   {blocks, near_tag, item, count}: if a block in `near_tag` touches one of its 6 faces, it gives `count` of `item`
  loot_set         {blocks: {block: item}, count}: the block always gives `count` of `item` (survives explosions)
  recipe_edit      {files, count}: the jar's own recipe <file> with its result count set to `count`
  loot_table       {path, json}: replace or add data/minecraft/loot_tables/<path>.json (e.g. blocks/gravel, entities/zombie)
  recipe           {file, json}: replace or add data/minecraft/recipes/<file>.json
  function         {name, lines}: a function (data/minecraft/functions/world/<name>.mcfunction) other rules call
  predicate        {name, json}: a predicate (data/minecraft/predicates/world/<name>.json) functions test
  tick             {name, lines[, predicate]}: a function run every tick (data/minecraft/tags/functions/tick.json lists them all)
  worldgen         {path, json}: add data/minecraft/worldgen/<path>.json (overrides a built-in worldgen entry for new worlds)
  day_speed        {extra}: every tick `time add <extra>`, so a day lasts 20 / (extra + 1) minutes
  java_patch       {file: net/minecraft/<path> (no .java; older configs call it `source`), edits: [[old, new], ...]}: the game's own source (MCP-Reborn,
                   the exact client) with each `old` (must occur once) replaced, compiled with javac 1.8 against the source
                   jar, and its classes swapped into the world jar. Only our edits are published, never the game's source.

    python setup/build_world.py configs/worlds/<name>.yaml [--repro]
    -> run_data/infra/worlds/<name>.jar and <name>.json (sha256, source sha256, config sha256)
    -> run_data/infra/worlds/<name>.helper/{craft,smelt}: the recipes Optimus-1's scripted craft/smelt helpers read in this
       world (OPTIMUS_HELPER_RECIPES=<that dir>, domains/minecraft/agent/tools/craft_helpers.py). craft/ is the helper's own
       recipe folder with the world's recipe rules applied (same file names as the jar); smelt/ holds one furnace recipe per
       result item, named after the result, because the smelt helper opens <target>.json (in two_smelt iron_nugget.json is
       both a crafting recipe and, by result, the ore smelt).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import ROOT  # noqa: E402

OUT = ROOT / "run_data/infra/worlds"
OFFSETS = ((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
STAMP = (1989, 11, 26, 0, 0, 0)  # the vanilla jar's own entry timestamp
LOOT = "data/minecraft/loot_tables/blocks/{}.json"
MCP_SRC = Path("/home/rag/data/official/NeurIPS24-Optimus-1/minerl/minerl/MCP-Reborn/src/main/java")
HELPER_RECIPES = Path("/home/rag/data/official/NeurIPS24-Optimus-1/src/optimus1/helper/recipes")  # the released helper's


def dumps(obj) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()


def condition(rule: dict) -> dict:
    if "light_min" in rule and rule.get("light_at") == "player":
        # 12-29: the light where the player stands, the value the agent's state line reports. With the light at the
        # block and its neighbours, ore gave nothing while the agent read light 12 to 14 and gave its item at light 8.
        return {"condition": "minecraft:entity_properties", "entity": "this",
                "predicate": {"location": {"light": {"light": {"min": int(rule["light_min"])}}}}}
    if "light_min" in rule:
        return {"condition": "minecraft:alternative",
                "terms": [{"condition": "minecraft:location_check", "offsetX": x, "offsetY": y, "offsetZ": z,
                           "predicate": {"light": {"light": {"min": int(rule["light_min"])}}}} for x, y, z in OFFSETS]}
    if "daytime" in rule:
        lo, hi = rule["daytime"]
        return {"condition": "minecraft:time_check", "value": {"min": lo, "max": hi}, "period": 24000}
    if rule.get("dry"):
        return {"condition": "minecraft:weather_check", "raining": False}
    if "near_tag" in rule:  # {tag, r}: the block gives nothing unless a block of the tag lies within r blocks (a cube)
        n = rule["near_tag"]
        rr = range(-int(n["r"]), int(n["r"]) + 1)
        return {"condition": "minecraft:alternative", "terms": [
            {"condition": "minecraft:location_check", "offsetX": x, "offsetY": y, "offsetZ": z,
             "predicate": {"block": {"tag": f"minecraft:{n['tag']}"}}} for x in rr for y in rr for z in rr if (x, y, z) != (0, 0, 0)]}
    if "deep_tool" in rule:  # {below: y, tools: [...]}: under height y the block gives nothing unless one of `tools` broke it
        d = rule["deep_tool"]
        return {"condition": "minecraft:alternative", "terms": [
            {"condition": "minecraft:location_check", "predicate": {"position": {"y": {"min": int(d["below"])}}}}] + [
            {"condition": "minecraft:match_tool", "predicate": {"item": f"minecraft:{t}"}} for t in d["tools"]]}
    if "tool_fresh" in rule:  # {tool: least durability left}: the block gives nothing once the tool is worn past it
        return {"condition": "minecraft:alternative", "terms": [
            {"condition": "minecraft:match_tool", "predicate": {"item": f"minecraft:{t}", "durability": {"min": int(left)}}}
            for t, left in rule["tool_fresh"].items()]}
    raise ValueError(f"loot_condition without a condition: {rule}")


MAX_DAMAGE = {"wooden": 59, "stone": 131, "iron": 250, "golden": 32, "diamond": 1561, "netherite": 2031}


def worn_look(src: zipfile.ZipFile, tool: str, left: int) -> dict:
    """Client assets that draw `tool` rusty once less than `left` durability remains: the item model gets a damage
    override (vanilla's own model predicate) pointing to a copy whose texture is the jar's own, with every pixel that
    is not handle-coloured (the stick's four colours) tinted to rust. Deterministic; made from the user's own jar."""
    import io

    from PIL import Image
    mx = MAX_DAMAGE[tool.split("_")[0]]
    model = json.loads(src.read(f"assets/minecraft/models/item/{tool}.json"))
    blunt = json.loads(json.dumps(model))
    blunt["textures"]["layer0"] = f"minecraft:item/{tool}_blunt"
    model["overrides"] = [{"predicate": {"damaged": 1, "damage": round((mx - left + 0.5) / mx, 4)},
                           "model": f"minecraft:item/{tool}_blunt"}]

    def rgba(name):
        return Image.open(io.BytesIO(src.read(f"assets/minecraft/textures/item/{name}.png"))).convert("RGBA")
    px = rgba("stick").load()
    handle = {px[x, y][:3] for x in range(16) for y in range(16) if px[x, y][3]}
    im = rgba(tool)
    px = im.load()
    for x in range(im.width):
        for y in range(im.height):
            r, g, b, a = px[x, y]
            if a and (r, g, b) not in handle:
                lum = (r + g + b) // 3
                px[x, y] = (min(255, lum + 40), lum // 2 + 12, lum // 5 + 4, a)
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=False)
    return {f"assets/minecraft/models/item/{tool}.json": dumps(model),
            f"assets/minecraft/models/item/{tool}_blunt.json": dumps(blunt),
            f"assets/minecraft/textures/item/{tool}_blunt.png": buf.getvalue()}


RULE_LOG_PATCH = {"kind": "java_patch", "file": "net/minecraft/block/Block", "edits": [[
    "   public void harvestBlock(World worldIn, PlayerEntity player, BlockPos pos, BlockState state, @Nullable TileEntity te, ItemStack stack) {\n",
    """   // custom world, evaluation only: which rule kept an action from giving its result (one JSON line per hit)
   private static java.util.List<String[]> WORLD_RULES;

   public static void worldRuleHit(String rule, World w, BlockPos pos, String what) {
      String path = System.getenv("OPTIMUS_RULE_LOG");
      try (java.io.FileWriter f = new java.io.FileWriter(path == null || path.isEmpty() ? "rule_hits.jsonl" : path, true)) {
         f.write("{\\"rule\\": \\"" + rule + "\\", \\"tick\\": " + w.getGameTime() + ", \\"daytime\\": " + (w.getDayTime() % 24000L) + ", \\"raining\\": " + w.isRaining() + ", \\"x\\": " + pos.getX() + ", \\"y\\": " + pos.getY() + ", \\"z\\": " + pos.getZ() + (what.isEmpty() ? "" : ", " + what) + "}\\n");
      } catch (java.io.IOException e) {
      }
   }

   public static String worldRuleWhat(World w, BlockPos pos, BlockState state, ItemStack stack) {
      return "\\"block\\": \\"" + Registry.BLOCK.getKey(state.getBlock()).getPath() + "\\", \\"tool\\": \\"" + Registry.ITEM.getKey(stack.getItem()).getPath() + "\\", \\"tool_damage\\": " + stack.getDamage() + ", \\"light\\": " + w.getLight(pos);
   }

   private static void worldRuleProbe(World w, PlayerEntity player, BlockPos pos, BlockState state, @Nullable TileEntity te, ItemStack stack) {
      if (!(w instanceof ServerWorld)) {
         return;
      }
      if (WORLD_RULES == null) {
         WORLD_RULES = new java.util.ArrayList<>();
         try (java.io.InputStream in = Block.class.getResourceAsStream("/data/minecraft/world_rules.txt")) {
            if (in != null) {
               java.io.BufferedReader r = new java.io.BufferedReader(new java.io.InputStreamReader(in, java.nio.charset.StandardCharsets.UTF_8));
               for (String l = r.readLine(); l != null; l = r.readLine()) {
                  if (!l.trim().isEmpty()) {
                     WORLD_RULES.add(l.trim().split(" "));
                  }
               }
            }
         } catch (java.io.IOException e) {
         }
      }
      String name = Registry.BLOCK.getKey(state.getBlock()).getPath();
      for (String[] rule : WORLD_RULES) {
         if (rule.length < 2 || !java.util.Arrays.asList(rule[1].split(",")).contains(name)) {
            continue;
         }
         LootContext.Builder b = (new LootContext.Builder((ServerWorld)w)).withRandom(new java.util.Random(pos.toLong())).withParameter(LootParameters.field_237457_g_, Vector3d.copyCentered(pos)).withParameter(LootParameters.TOOL, stack).withParameter(LootParameters.BLOCK_STATE, state).withNullableParameter(LootParameters.THIS_ENTITY, player).withNullableParameter(LootParameters.BLOCK_ENTITY, te);
         if (((ServerWorld)w).getServer().getLootTableManager().getLootTableFromLocation(new net.minecraft.util.ResourceLocation("minecraft", "world/probe/" + rule[0].toLowerCase())).generate(b.build(net.minecraft.loot.LootParameterSets.BLOCK)).isEmpty()) {
            worldRuleHit(rule[0], w, pos, worldRuleWhat(w, pos, state, stack));
         }
      }
   }

   public void harvestBlock(World worldIn, PlayerEntity player, BlockPos pos, BlockState state, @Nullable TileEntity te, ItemStack stack) {
      worldRuleProbe(worldIn, player, pos, state, te, stack);
"""]]}


def swap_table(block_item: str, alt_item: str, count: int, when_alt: dict) -> dict:
    """One pool: `alt_item` x count if `when_alt` holds, else the block's own item (both survive explosions)."""
    return {"type": "minecraft:block", "pools": [{"rolls": 1, "conditions": [{"condition": "minecraft:survives_explosion"}],
            "entries": [{"type": "minecraft:alternatives", "children": [
                {"type": "minecraft:item", "name": f"minecraft:{alt_item}", "conditions": [when_alt],
                 "functions": [{"function": "minecraft:set_count", "count": count}]},
                {"type": "minecraft:item", "name": f"minecraft:{block_item}"}]}]}]}


def edits(cfg: dict, src: zipfile.ZipFile) -> dict:
    """path in the jar -> new bytes."""
    out: dict = {}
    ticks: list = []

    def table(b):
        p = LOOT.format(b)
        return json.loads(out[p]) if p in out else json.loads(src.read(p))

    for r in cfg.get("rules", []):
        k = r["kind"]
        if k == "loot_condition":
            for b in r["blocks"]:
                t = table(b)
                for pool in t["pools"]:
                    pool.setdefault("conditions", []).append(condition(r))
                out[LOOT.format(b)] = dumps(t)
            if r.get("worn_look"):  # the cue: a tool past its tool_fresh limit is drawn rusty (hand and hotbar)
                for tool, left in r["tool_fresh"].items():
                    out.update(worn_look(src, tool, int(left)))
        elif k == "loot_tool_swap":
            no_tool = {"condition": "minecraft:inverted", "term": {"condition": "minecraft:alternative", "terms": [
                {"condition": "minecraft:match_tool", "predicate": {"item": f"minecraft:{t}"}} for t in r["tools"]]}}
            for b, item in r["blocks"].items():
                out[LOOT.format(b)] = dumps(swap_table(b, item, int(r["count"]), no_tool))
        elif k == "loot_below_swap":
            below = {"condition": "minecraft:location_check", "offsetY": -1,
                     "predicate": {"block": {"tag": f"minecraft:{r['below_tag']}"}}}
            for b in r["blocks"]:
                out[LOOT.format(b)] = dumps(swap_table(b, r["item"], int(r["count"]), below))
        elif k == "loot_near_swap":
            near = {"condition": "minecraft:alternative", "terms": [
                {"condition": "minecraft:location_check", "offsetX": x, "offsetY": y, "offsetZ": z,
                 "predicate": {"block": {"tag": f"minecraft:{r['near_tag']}"}}} for x, y, z in OFFSETS[1:]]}
            for b in r["blocks"]:
                out[LOOT.format(b)] = dumps(swap_table(b, r["item"], int(r["count"]), near))
        elif k == "loot_set":
            for b, item in r["blocks"].items():
                out[LOOT.format(b)] = dumps({"type": "minecraft:block", "pools": [{"rolls": 1, "conditions": [
                    {"condition": "minecraft:survives_explosion"}], "entries": [{"type": "minecraft:item", "name": f"minecraft:{item}",
                    "functions": [{"function": "minecraft:set_count", "count": int(r.get("count", 1))}]}]}]})
        elif k == "recipe_edit":
            for f in r["files"]:
                path = f"data/minecraft/recipes/{f}.json"
                j = json.loads(out[path]) if path in out else json.loads(src.read(path))
                j["result"]["count"] = int(r["count"])
                out[path] = dumps(j)
        elif k == "recipe":
            out[f"data/minecraft/recipes/{r['file']}.json"] = dumps(r["json"])
        elif k == "loot_table":
            out[f"data/minecraft/loot_tables/{r['path']}.json"] = dumps(r["json"])
        elif k == "tick":
            if r.get("predicate"):  # the predicate its lines test, written with it so that one rule is one entry
                out[f"data/minecraft/predicates/world/{r['name']}.json"] = dumps(r["predicate"])
            out[f"data/minecraft/functions/world/{r['name']}.mcfunction"] = ("\n".join(r["lines"]) + "\n").encode()
            ticks.append(f"minecraft:world/{r['name']}")
        elif k == "predicate":  # {name, json}: data/minecraft/predicates/world/<name>.json, for `execute if predicate minecraft:world/<name>`
            out[f"data/minecraft/predicates/world/{r['name']}.json"] = dumps(r["json"])
        elif k == "function":
            out[f"data/minecraft/functions/world/{r['name']}.mcfunction"] = ("\n".join(r["lines"]) + "\n").encode()
        elif k == "worldgen":  # e.g. configured_feature/ore_iron: read when a new world is generated
            out[f"data/minecraft/worldgen/{r['path']}.json"] = dumps(r["json"])
        elif k == "java_patch":
            pass  # compiled together below
        elif k == "day_speed":
            out["data/minecraft/functions/world/day_speed.mcfunction"] = f"time add {int(r['extra'])}\n".encode()
            ticks.append("minecraft:world/day_speed")
        else:
            raise ValueError(f"unknown rule kind {k}")
    patches = [r for r in cfg.get("rules", []) if r["kind"] == "java_patch"]
    if cfg.get("rule_log"):
        # Evaluation only, never shown to the agent: the game appends one line to the file named by OPTIMUS_RULE_LOG
        # each time a rule keeps an action from giving its result. For a loot_condition rule with an `id`, a probe
        # loot table holds the rule's condition alone; when a block of the rule is mined, the game evaluates the
        # probe with the same loot context and logs the rule when it gives nothing. java_patch rules log themselves
        # by calling Block.worldRuleHit.
        lines = []
        for r in cfg.get("rules", []):
            if r["kind"] == "loot_condition" and r.get("id"):
                out[f"data/minecraft/loot_tables/world/probe/{r['id'].lower()}.json"] = dumps({"type": "minecraft:block", "pools": [
                    {"rolls": 1, "conditions": [condition(r)], "entries": [{"type": "minecraft:item", "name": "minecraft:stone"}]}]})
                lines.append(f"{r['id']} {','.join(r['blocks'])}")
        out["data/minecraft/world_rules.txt"] = ("\n".join(lines) + "\n").encode()
        patches = patches + [RULE_LOG_PATCH]
    if patches:
        out.update(compile_patches(patches, src.filename))
    if ticks:
        out["data/minecraft/tags/functions/tick.json"] = dumps({"replace": False, "values": ticks})
    return out


def apply_edit(text: str, e, source: str) -> str:
    """One java_patch edit. Authoring form [old, new]: `old` must occur once. Release form (scripts/export_world_release.py)
    {lines: [a, b], sha256, new}: lines a..b (1-based) of the user's own MCP-Reborn source must hash to sha256 (so no
    game code ships with the benchmark); they are replaced by `new`."""
    if isinstance(e, dict):
        lines = text.split("\n")
        a, b = e["lines"]
        span = "\n".join(lines[a - 1:b])
        assert hashlib.sha256(span.encode()).hexdigest() == e["sha256"], f"{source}: lines {a}-{b} differ from the expected source"
        return "\n".join(lines[:a - 1] + [e["new"]] + lines[b:])
    old, new = e
    assert text.count(old) == 1, f"{source}: edit not found exactly once: {old[:60]!r}"
    return text.replace(old, new)


def compile_patches(patches: list, jar: str) -> dict:
    """Edited game sources -> {class path in the jar: bytes} for every class javac emits for them."""
    with tempfile.TemporaryDirectory() as d:
        srcs, texts = [], {}
        for r in patches:  # edits of several rules on one file are applied to the same text, in rule order
            src_ = r.get("file") or r["source"]  # `source` of a java_patch is the file; `file` in configs where `source` is taken
            text = texts.get(src_) or (MCP_SRC / f"{src_}.java").read_text(encoding="utf-8")
            for e in r["edits"]:
                text = apply_edit(text, e, src_)
            texts[src_] = text
        for src_, text in texts.items():
            f = Path(d) / "src" / f"{src_}.java"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
            srcs.append(str(f))
        (Path(d) / "out").mkdir()
        res = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-cp", jar,
                              "-d", str(Path(d) / "out"), *srcs], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"javac failed:\n{res.stderr[-3000:]}")
        return {str(c.relative_to(Path(d) / "out")): c.read_bytes() for c in sorted((Path(d) / "out").rglob("*.class"))}


def active(cfg: dict) -> dict:
    """The config with only the rules that are switched on (a rule with `enabled: false` is left out of the jar and
    of the helper recipes). The other per-rule fields the builder does not read (`id`, `source`, `truth`) are for the
    paper's tables and for evaluation; nothing of a world config is ever shown to the agent."""
    return {**cfg, "rules": [r for r in cfg.get("rules") or [] if r.get("enabled", True)]}


def build(cfg_path: Path, dest: Path) -> str:
    cfg = active(yaml.safe_load(open(cfg_path)))
    src_path = ROOT / cfg.get("base_jar", "run_data/infra/mcprec-6.13-saveall.jar")
    tmp = dest.with_suffix(".part")
    with zipfile.ZipFile(src_path) as zi:
        new = edits(cfg, zi)
        names = set(zi.namelist())
        with zipfile.ZipFile(tmp, "w") as zo:
            for item in zi.infolist():
                data = new.pop(item.filename, None)
                zo.writestr(item, data if data is not None else zi.read(item.filename), compress_type=item.compress_type)
            for path in sorted(new):  # files the vanilla jar does not have (functions, tick tag, new recipes)
                assert path not in names
                zi_new = zipfile.ZipInfo(path, STAMP)
                zi_new.compress_type = zipfile.ZIP_DEFLATED
                zo.writestr(zi_new, new[path])
    shutil.move(tmp, dest)
    return hashlib.sha256(dest.read_bytes()).hexdigest()


def build_helper(cfg: dict, dest: Path) -> str:
    """The helper's recipe folders for this world (see the module doc); returns a sha256 over all their files."""
    if dest.exists():
        shutil.rmtree(dest)
    craft, smelt = dest / "craft", dest / "smelt"
    craft.mkdir(parents=True)
    smelt.mkdir()
    for f in sorted(HELPER_RECIPES.glob("*.json")):
        (craft / f.name).write_bytes(f.read_bytes())
    for r in cfg.get("rules", []):
        if r["kind"] == "recipe":
            (craft / f"{r['file']}.json").write_bytes(dumps(r["json"]))
        elif r["kind"] == "recipe_edit":
            for f in r["files"]:
                j = json.loads((craft / f"{f}.json").read_text())
                j["result"]["count"] = int(r["count"])
                (craft / f"{f}.json").write_bytes(dumps(j))
    by_result: dict = {}
    for f in sorted(craft.glob("*.json")):
        j = json.loads(f.read_text())
        if j.get("type") != "minecraft:smelting":
            continue
        res = j["result"].split(":")[-1]
        if res not in by_result or f.stem == res:  # the file named after its result wins, else the first by name
            by_result[res] = f
    for res, f in sorted(by_result.items()):
        (smelt / f"{res}.json").write_bytes(f.read_bytes())
    h = hashlib.sha256()
    for f in sorted(dest.rglob("*.json")):
        h.update(str(f.relative_to(dest)).encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--repro", action="store_true", help="build twice into a temp dir and compare the bytes")
    a = ap.parse_args()
    cfg_path = Path(a.config).resolve()
    name = yaml.safe_load(open(cfg_path))["name"]
    OUT.mkdir(parents=True, exist_ok=True)
    if a.repro:
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            h1, h2 = build(cfg_path, Path(d) / "a.jar"), build(cfg_path, Path(d) / "b.jar")
            cfg = active(yaml.safe_load(open(cfg_path)))
            r1, r2 = build_helper(cfg, Path(d) / "a.helper"), build_helper(cfg, Path(d) / "b.helper")
        ok = h1 == h2 and r1 == r2
        print(json.dumps({"world": name, "repro": ok, "sha256": h1, "helper_sha256": r1}))
        return 0 if ok else 1
    jar = OUT / f"{name}.jar"
    h = build(cfg_path, jar)
    cfg = active(yaml.safe_load(open(cfg_path)))
    src = ROOT / cfg.get("base_jar", "run_data/infra/mcprec-6.13-saveall.jar")
    hh = build_helper(cfg, OUT / f"{name}.helper")
    meta = {"world": name, "jar": str(jar.relative_to(ROOT)), "sha256": h, "helper_sha256": hh,
            "config_sha256": hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
            "base_jar_sha256": hashlib.sha256(src.read_bytes()).hexdigest(), "minerl": "1.0.2", "minecraft": "1.16.5"}
    (OUT / f"{name}.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
