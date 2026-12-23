# Rule catalogue from survival overhauls (read-only web research, 2026-12-23)

Criteria: 1 form (ordinary action, different outcome under a condition), 2 observable condition, 3 met as failure/surprise, 4 obvious guess plausibly wrong, 5 retry possible.
"verified" = the documentation page in the URL column was opened and the rule was read there. "snippet" = seen in a search-result summary only, page not opened. Numbers are from the page read; the summarizer that read the pages can misquote, so re-check a number before it is cited in the paper.

URL prefixes: TFC = https://terrafirmacraft.github.io/Field-Guide/en_us ; VS = https://wiki.vintagestory.at ; DS = https://dontstarve.wiki.gg/wiki

| # | source | URL | rule | action | condition | outcome | stage | criteria (failures) | verified |
|---|---|---|---|---|---|---|---|---|---|
| 1 | TerraFirmaCraft | TFC/metalworking/charcoal_forge.html | Charcoal forge needs a chimney: block above must be air (or a crucible) and that block or one of 8 neighbours must see the sky | smelt/heat | block above + sky access | forge does not work | iron | 1-5 | verified |
| 2 | TerraFirmaCraft | TFC/metalworking/charcoal_forge.html | Forge maximum temperature is capped unless a bellows is placed adjacent, one block up | smelt/heat | adjacent bellows | hotter metals never reach working/melting temperature | iron+ | 1-5 | verified |
| 3 | TerraFirmaCraft | TFC/metalworking/blast_furnace.html | Blast furnace melts iron only with bellows; steel temperatures need a tuyere in the slot; ore and flux must be equal in number | smelt | bellows, tuyere, flux count | ore does not melt | iron/late | 1-5 (4 weak: documented checklist) | verified |
| 4 | TerraFirmaCraft | TFC/metalworking/anvils.html | An anvil works only metals of its own tier and welds one tier higher | craft (smith) | anvil material vs metal tier | item cannot be worked | iron/late/armor | 1-5 | verified |
| 5 | TerraFirmaCraft | TFC/metalworking/anvils.html | Metal can be worked only while hot enough ("Can Work"); it cools during work | craft (smith) | item temperature | hammering has no effect until reheated | iron/armor | 1-5 | verified |
| 6 | TerraFirmaCraft | TFC/metalworking/anvils.html | Welding needs flux in the anvil and both pieces at welding heat | craft | flux present, temperature | weld fails | iron/armor | 1-5 | verified |
| 7 | TerraFirmaCraft | TFC/metalworking/anvils.html | Overworking (target leaves the bar) destroys the ingot | craft | number/order of hammer steps | ingot lost | iron | 1,3,5 (2 weak, skill minigame) | verified |
| 8 | TerraFirmaCraft | TFC/getting_started/finding_ores.html | Molten metal in a vessel solidifies; mold filling stops until the vessel is reheated | craft (cast) | vessel temperature/time since heating | casting stops half-way | stone->metal | 1-5 | verified |
| 9 | TerraFirmaCraft | TFC/metalworking/crucible.html | Crucible heats only with a heat source directly below; metal can be extracted only while molten | smelt | block below, temperature | nothing melts / output locked | iron | 1-5 | verified |
| 10 | TerraFirmaCraft | TFC/metalworking/bloomery.html | Iron ore heated normally gives cast iron; usable wrought iron comes only from a bloomery bloom worked on a tier-II anvil | smelt | device used | ingot is unusable for tools | iron | 1,3,4,5 (2 weak: device, not environment) | verified |
| 11 | TerraFirmaCraft | TFC/core_mechanics/lighting.html | Torches are made by heating sticks in a fire, not by crafting; a torch dropped in water turns into ash and sticks | craft/light | heat source; water | recipe fails / torch destroyed | wood | 1-5 | verified |
| 12 | TerraFirmaCraft | TFC/core_mechanics/lighting.html | Candles (10 days) and jack o'lanterns (4 days) burn out and revert | light | elapsed time | light source goes dark | any | 1,2,3,5 (4 weak) | verified |
| 13 | TerraFirmaCraft | TFC/core_mechanics/support_beams.html | Mining or chiseling raw rock near unsupported raw rock starts a collapse; stairs, slabs and smooth stone do not count as support | mine | what is under/around the rock | cave-in | stone+ | 1-5 | verified |
| 14 | TerraFirmaCraft | TFC/core_mechanics/support_beams.html | Ore caught in a collapse degrades one grade (rich->normal->poor->cobble); mineral ores become cobble | mine | collapse happened | ore yields less or nothing | iron/late | 1-5 | verified |
| 15 | TerraFirmaCraft | TFC/core_mechanics/support_beams.html | Dirt, clay, gravel, sand, cobblestone slide down slopes and cannot stack more than one high without side support | place | neighbours of placed block | block slides away | any | 1-5 | verified |
| 16 | TerraFirmaCraft | TFC/getting_started/firepit.html | Fire starting can fail; each kindling item (straw, paper, pinecone) adds 10% success | light | kindling count | no fire | wood | 1,2,3,5 (4 weak) | verified |
| 17 | TerraFirmaCraft | TFC/getting_started/firepit.html | Impure fuels (pinecones, fallen leaves) do not get hot enough for most cooking | cook | fuel type | food never cooks | wood | 1-5 | verified |
| 18 | TerraFirmaCraft | TFC/food/decay.html | Food cooked in a charcoal forge/crucible expires faster (x0.8); on a grill slower (x1.25) | cook | cooking device | shelf life differs | any | 1,2,5 (3 weak, delayed) | verified |
| 19 | TerraFirmaCraft | TFC/food/decay.html | Food rots over time; sealed large vessel doubles life; food in chests attracts rats | store/eat | container, sealed or not | rotten food, no hunger restored | any | 1-5 | verified |
| 20 | TerraFirmaCraft | TFC/getting_started/a_place_to_sleep.html | Thatch bed sets spawn but cannot skip the night | sleep | bed type | night not skipped | wood | 1,2,3,5 (4 weak) | verified |
| 21 | TerraFirmaCraft | TFC/mechanics/wooden_buckets.html | Wooden bucket cannot place a source block; poured fluid vanishes | place water | bucket material | no permanent water | wood-iron | 1-5 | verified |
| 22 | TerraFirmaCraft | TFC/food/crops.html | Each crop grows only inside its temperature range and hydration range, and dies outside | plant | temperature, soil hydration | no growth / dead crop | any | 1-5 | verified |
| 23 | TerraFirmaCraft | TFC/food/hydration.html | Farmland hydration: +40% with fresh water within 4 blocks; sand/gravel BELOW farmland halves it; clay below doubles it | plant | water distance, block under farmland | crop grows or not | any | 1-5 (strong on 4: hidden block below) | verified |
| 24 | TerraFirmaCraft | TFC/food/crops.html | Green beans/tomatoes need a stick to fully grow; rice must be waterlogged | plant | stick placed / water | growth stalls | any | 1-5 | verified |
| 25 | TerraFirmaCraft | TFC/getting_started/building_materials.html | Wet mud bricks harden only when placed in a dry location (one day) | place/craft | wet vs dry location | bricks stay wet | wood | 1-5 | verified |
| 26 | TerraFirmaCraft | TFC/core_mechanics/size_and_weight.html | Carrying one huge+very heavy item (anvil, sealed barrel, crucible) raises hunger; two give Overburdened (very slow) | travel | what is carried | slow movement | iron | 1-5 | verified |
| 27 | TerraFirmaCraft | TFC/getting_started/pit_kiln.html | Clay is fired only in a 1x1 pit covered with 8 straw + 8 logs and lit; takes 6 h | smelt (fire clay) | pit, cover layers | furnace-style firing fails | stone | 1,3,5 (2,4 weak) | verified |
| 28 | TerraFirmaCraft | TFC/metalworking/charcoal_pit.html | Charcoal comes only from log piles fully enclosed by solid non-flammable blocks, lit then covered | smelt (charcoal) | enclosure completeness, block flammability | logs burn away, no charcoal | stone-iron | 1-5 | verified |
| 29 | TerraFirmaCraft | TFC/getting_started/building_materials.html | Straw drops only when plants are broken with a knife | harvest | tool held | no drop | wood | 1-5 | verified |
| 30 | TerraFirmaCraft | TFC/mechanics/lamps.html | Lamps consume liquid fuel (tallow 2 h/unit, olive oil 6 h/unit); lava only in blue/red steel lamps | light | fuel type, lamp material | lamp goes out / refuses lava | late | 1,2,3,5 (4 weak) | verified |
| 31 | Vintage Story | VS/Torch | A torch held in either hand is extinguished on entering deep water | travel/light | player in water | torch goes out | any | 1-5 | verified |
| 32 | Vintage Story | VS/Torch | Torch in a (brass) torch holder never burns out, but rain or flooding still extinguishes it | light | holder block, sky exposure | stays lit / goes out | iron | 1-5 | verified |
| 33 | Vintage Story | VS/Torch | A burnt-out torch cannot be relit; an extinguished one can, from a lit torch or any fire device | light | torch state (burnt vs wet) | relight fails | any | 1-5 | verified |
| 34 | Vintage Story | VS/Pit_kiln | Rain or snow extinguishes a pit kiln and resets progress to zero; a non-flammable roof prevents it | smelt (fire clay) | precipitation + sky access | firing fails, restart | stone | 1-5 | verified |
| 35 | Vintage Story | VS/Pit_kiln | Pit kiln cannot be built next to a flammable block or a non-full block | place | neighbouring blocks | placement refused | stone | 1-5 | verified |
| 36 | Vintage Story | VS/Pit_kiln | A burning kiln ignites flammables within 2 blocks horizontally / 3 vertically | light | nearby flammable blocks | base burns | any | 1-5 | verified |
| 37 | Vintage Story | VS/Fuel | Fuel sets the reachable temperature: firewood 700 C, peat 900, brown coal 1100, black coal 1200, charcoal 1300; copper needs 1084 C, so wood never melts it | smelt | fuel type | ore never melts | iron/gold | 1-5 (strong) | verified |
| 38 | Vintage Story | VS/Fuel , VS/Bloomery | Each device accepts only some fuels (bloomery: >=1200 C fuels only; pit kiln refuses anthracite); wrong fuel is refused | smelt | fuel type per device | fuel not accepted | iron | 1-5 | verified |
| 39 | Vintage Story | VS/Bloomery | Bloomery will not ignite with too little fuel for its contents; leftovers below a full batch stay unprocessed | smelt | fuel:ore ratio (1 per 20 nuggets) | no ignition / leftovers | iron | 1-5 | verified |
| 40 | Vintage Story | VS/Bloomery | Bloomery output is retrieved only by breaking the bloomery (bricks partly lost) | smelt | - | device consumed | iron | 1,3 (2,4 weak) | verified |
| 41 | Vintage Story | VS/Casting | Iron cannot be melted in a crucible at all; it needs the bloomery | smelt | ore type vs device | ore never melts | iron | 1,3,4,5 (2 weak) | verified |
| 42 | Vintage Story | VS/Charcoal_pit | Charcoal pit must be sealed airtight with non-combustible blocks within 30 s of lighting, with no gaps inside; otherwise the wood burns to ash | smelt (charcoal) | gaps, shell material, time to seal | nothing produced | stone-iron | 1-5 (strong) | verified |
| 43 | Vintage Story | VS/Charcoal_pit | Opening the pit door mid-burn resets the 18 h timer | smelt | door opened | process restarts | iron | 1-5 | verified |
| 44 | Vintage Story | VS/Fuel , VS/Smithing | A forge without bellows reaches only 60% of fuel temperature (charcoal 750 instead of 1232 C) | smelt/heat | bellows used | steel/iron work temperature not reached | iron/late | 1-5 | verified |
| 45 | Vintage Story | VS/Smithing | Metal is workable only above 50% of its melting point (iron bloom >700 C); it cools on the anvil | craft (smith) | item temperature | hammer does nothing | iron/armor | 1-5 | verified |
| 46 | Vintage Story | VS/Casting , VS/Bloomery | Hot items (crucible, fresh bloom at 900 C) need tongs in the off-hand, or the player burns | carry | what is held in off-hand | damage | iron | 1-5 | verified |
| 47 | Vintage Story | VS/Casting | Changing crucible contents after heating began resets temperature; a cooled crucible solidifies; two metals cannot be mixed in a mold | smelt/cast | time off heat, contents changed | cast fails | iron/gold | 1-5 | verified |
| 48 | Vintage Story | VS/Casting | Nugget count below the mold requirement (100 units = 20 nuggets) cannot be cast; alloys need ratio ranges | craft | amounts/ratios | "too small to cast" | iron/gold | 1,2,3,5 | verified |
| 49 | Vintage Story | VS/Steel_making | Cementation furnace: each firing damages refractory bricks (10% / 5% / 0.1% by tier); furnace will not run with a damaged, missing or chiseled block, or a non-full coffin | smelt | block wear, structure completeness | no steel | late (diamond analogue) | 1-5 | verified |
| 50 | Vintage Story | VS/Quenching | Quenching a tool head heated to 815-1050 C in water adds durability/power but each quench adds shatter chance (5%, 10%, 13%); tempering at 550-700 C lowers it | craft | item temperature, number of quenches | tool head shatters | late/armor | 1-5 | verified (pre-release page) |
| 51 | Vintage Story | VS/Food_preservation , VS/Room | Food spoils; rate depends on container and on a cellar: enclosed room <=7x7x7 with soil/stone/ceramic walls, little sunlight; wooden doors and sunlight reduce the effect | store | room size, wall material, light | food rots faster/slower (0.26x best) | any | 1-5 (strong on 4) | verified |
| 52 | Vintage Story | VS/Room | A space counts as a room only if fully enclosed and <=14x14x14; fences, crude doors, grated trapdoors, path blocks do not seal it | place/build | enclosure, size | warmth, cellar, greenhouse effects silently absent | any | 1-5 (strong on 4) | verified |
| 53 | Vintage Story | VS/Temperature | Rain on an unroofed player adds wetness, lowering felt temperature up to 13.5 C; below threshold for 3 h causes damage; held torches do not warm | travel | wetness, roof overhead, clothing | freezing damage | any | 1-5 | verified |
| 54 | Vintage Story | VS/Temperature , VS/Room | Heat sources warm about 3x farther inside a room than in the open | light (fire) | enclosed room | no warming outdoors | any | 1-5 | verified |
| 55 | Vintage Story | VS/Satiety | Hunger drains +20% with anything in the off-hand, up to +25% in cold outdoors, x0.25 when standing still | eat/travel | off-hand item, temperature, room | faster starvation | any | 1,2,5 (3 weak) | verified |
| 56 | Vintage Story | VS/Farming | Crops slow 10% per light level below 19 and stop at <=9; stop at 0 C; stop below 10% moisture | plant | light, temperature, moisture | no growth | any | 1-5 | verified |
| 57 | Vintage Story | VS/Farming | Water moistens farmland only horizontally within 3 blocks (75/50/25%); water below does nothing; salt water kills crops | plant | water position and type | dry soil / dead crop | any | 1-5 (strong on 4) | verified |
| 58 | Vintage Story | VS/Farming | Each crop drains one nutrient (N, P or K); replanting the same crop grows at 10-30% speed | plant | previous crop on that block | slow growth, low yield | any | 1-5 | verified |
| 59 | Vintage Story | VS/Room | Greenhouse: enclosed room with >=50% skylight gives crops +5 C, rechecked every 4 h; fully underground fails | plant | glass roof share | crop survives cold or not | any | 1-5 | verified |
| 60 | Vintage Story | VS/Mining | Blocks broken with the prospecting pick drop nothing | mine | tool held | no drop | iron | 1-5 | verified |
| 61 | Vintage Story | VS/Mining | Ore drops chunks that must be hammered into nuggets before smelting; "crushed" forms cannot be smelted | smelt | processing step done | item refused by crucible | iron | 1,3,5 (2 weak) | verified |
| 62 | Vintage Story | VS/Tree | Felling a tree with the axe first gives very few sticks/seeds; leaves broken by hand first give more | chop | order of actions | no saplings | wood | 1-5 | verified |
| 63 | Vintage Story | VS/Clay_oven | Oven bakes only between 160 and 300 C after the firewood has burnt out; too long gives charred bread; below 160 C nothing bakes | cook | oven temperature, time | raw or charred food | any | 1-5 | verified |
| 64 | Vintage Story | VS/Bed | Sleeping does not set spawn; sleep length depends on bed (7 / 8.5 / 9.5 h); no sleeping during a temporal storm | sleep | bed type, storm | wakes early / refused | any | 1,2,3,5 | verified |
| 65 | Vintage Story | VS/Temporal_stability | Unstable areas (more common underground) drain a stability gauge; below 12% the player takes damage; surface restores it | mine/travel | location/depth | damage, distortion | late (deep mining) | 1,2,3,5 (4 ok) | verified |
| 66 | Vintage Story | VS/Smithing | Product choice on the anvil cannot be undone; split removes voxels permanently | craft | - | wasted ingot | iron | 1,3 | verified |
| 67 | Valheim | https://timesaver.gg/blog/valheim-smelter-blast-furnace-guide-kiln-eitr-refinery | Smelter, kiln and blast furnace stop if smoke cannot escape for 4 s; need about 4x2x2 m of open air above or a chimney | smelt | blocks above the furnace | furnace stops | iron/late | 1-5 (strong) | verified (guide site; wiki returned 401/402) |
| 68 | Valheim | https://www.pcgamesn.com/valheim/building-tips-guide | Workbench cannot be used without a roof; only roof pieces count, a flat floor above does not | craft | roof above station | crafting refused | any | 1-5 (strong) | verified (guide site) |
| 69 | Valheim | https://allthings.how/valheim-how-to-build-and-sleep-in-a-bed/ | Campfire/hearth can be placed only on natural ground or stone, not on wooden floor | place/light | block below | placement refused | any | 1-5 | verified (guide site) |
| 70 | Valheim | https://www.gamepressure.com/valheim/building/zde2ae | Rain extinguishes a campfire with no roof | light | rain + roof | fire out, cooking stops | any | 1-5 | verified (guide site) |
| 71 | Valheim | https://gamerant.com/valheim-build-fire-indoors/ | A roofed fire with no smoke outlet fills the room with smoke and damages the player; a straight open shaft lets rain put the fire out; an angled roof piece solves both | light | roof shape above fire | smoke damage or fire out | any | 1-5 (strong: two interacting causes) | verified (guide site) |
| 72 | Valheim | https://allthings.how/valheim-how-to-build-and-sleep-in-a-bed/ | Sleep needs all of: roof + 80% cover, lit fire in range (torch does not count), not wet, afternoon/night, no enemies | sleep | cover, fire, wetness, time | sleep refused | any | 1-5 (strong: five joint conditions) | verified (guide site) |
| 73 | Valheim | https://www.gamepressure.com/valheim/building/zde2ae | Unroofed wooden pieces lose up to half durability in rain | place/build | roof cover | blocks weaken | any | 1,2,5 (3 weak) | verified (guide site) |
| 74 | Valheim | https://www.gamepressure.com/valheim/building/zde2ae | Structural support: at most 7 wooden pieces up/out from a grounded piece; the next one breaks; stone base doubles the height | place | distance from ground support | block falls apart | any | 1-5 | verified (guide site) |
| 75 | Valheim | https://timesaver.gg/blog/valheim-smelter-blast-furnace-guide-kiln-eitr-refinery | Each furnace accepts only its own ores (blast furnace refuses smelter ores and the reverse); furnaces must stand on terrain or stone | smelt | ore tier vs furnace, block below | ore refused | late | 1,3,5 (2,4 weak) | verified (guide site) |
| 76 | Valheim | https://timesaver.gg/blog/valheim-smelter-blast-furnace-guide-kiln-eitr-refinery | Ore and metal bars cannot be carried through a portal | travel | inventory contents | teleport refused | iron/gold/late | 1-5 | verified (guide site) |
| 77 | Don't Starve | DS/Campfire | Rain makes a campfire burn fuel up to 250% faster and a stone fire pit up to 200% faster | light/fuel | rain intensity, fire type | fire dies early | any | 1-5 | verified |
| 78 | Don't Starve | DS/Torch | A held torch burns up to 150% faster in rain unless the player is sheltered | light | rain, shelter overhead | torch used up | any | 1-5 | verified |
| 79 | Don't Starve | DS/Wetness | At wetness >=35 held tools become slippery and can drop from the hand when used | mine/chop | player wetness | tool falls, action fails | any | 1-5 (strong) | verified |
| 80 | Don't Starve | DS/Wetness | Waterlogged fuel (wet logs) burns for 75% of the dry time; items in containers stay dry | fuel | fuel wetness, storage | shorter burn | any | 1-5 | verified |
| 81 | Don't Starve | DS/Spoilage | Spoilage multipliers: ice box 0.5, wet 1.3, >70 degrees 1.25, <0 degrees 0.75; stale food gives 2/3 hunger and 1/3 health, spoiled 1/2 and none | eat/store | container, wetness, temperature | weaker food | any | 1-5 | verified |
| 82 | Don't Starve | DS/Campfire , DS/Fire | An open campfire at high fuel ignites nearby flammables; a stone-ringed fire pit does not | light | fuel level, ring of stone, distance | forest/base burns | any | 1-5 | verified |
| 83 | Don't Starve | DS/Farm | Crops grow only in light (stop at night unless lit), not in winter, twice as fast above 28 degrees | plant | light, season, temperature | no growth | any | 1-5 | verified |
| 84 | Don't Starve | DS/Wetness , DS/Freezing | Wetness lowers felt temperature up to 30 degrees; standing under a tree cuts wetness gain 35%; below 0 the player takes 1.25 hp/s | travel | wetness, cover, fire distance | freezing damage | any | 1-5 | verified |
| 85 | Don't Starve | DS/Campfire | A fire that held >=3/4 fuel when it went out leaves charcoal, otherwise ash | fuel | fuel level at burnout | different by-product | any | 1,2,5 | verified |
| 86 | Tough As Nails | https://github-wiki-see.page/m/Glitchfiend/ToughAsNails/wiki/Body-Temperature | Body temperature: cold above Y 160, warm below Y -32, colder at night, colder when wet, heated/cooled by blocks within 8 blocks; extremes damage | travel/mine | height, time, wetness, nearby blocks | hypothermia/hyperthermia | late (deep mining heat) | 1-5 | verified |
| 87 | Tough As Nails | https://github.com/Glitchfiend/ToughAsNails/wiki/Thirst | Unpurified water can give the Thirst effect; rain-collector or purified water does not; very low thirst stops sprinting and regeneration | drink | water source | thirst drains faster | any | 1-5 | verified |
| 88 | Serene Seasons | https://github.com/Glitchfiend/SereneSeasons/wiki/Crop-Fertility | Out-of-season crops grow very slowly (config: not at all / die); glass within 16 blocks above, or below Y 48 without sky, restores growth | plant | season, glass above, depth | no growth | any | 1-5 (strong) | verified |
| 89 | EnviroMine | https://ftbwiki.org/EnviroMine | Air quality falls below Y 48 and near burning torches, active furnaces, fire, lava; rises near plants/leaves; low air gives slowness and mining fatigue | mine/smelt/light | depth, number of flames nearby, plants | mining slows | iron-diamond (deep mining) | 1-5 (strong: the torch that helps also hurts) | verified |
| 90 | EnviroMine | https://ftbwiki.org/EnviroMine | Hydration: dirty water sickens, salt water dehydrates, cold water cools; at 15% hydration mining fatigue | drink/mine | water type | mining slows | any | 1-5 | verified |
| 91 | EnviroMine | https://ftbwiki.org/EnviroMine | Standing in water lowers ambient temperature 10 degrees; blocks in the hotbar also change temperature | travel | in water, hotbar contents | over/under-heating | any | 1-5 | verified |
| 92 | GT New Horizons | https://wiki.gtnewhorizons.com/wiki/Beginner_Tips | Rain falling on a machine makes it explode; machines need a cover | smelt/craft | rain + sky access | machine destroyed | redstone/late | 1-5 | verified |
| 93 | GT New Horizons | https://wiki.gtnewhorizons.com/wiki/Beginner_Tips | Adding water to an already hot boiler explodes it | place water | boiler temperature | explosion | late | 1-5 | verified |
| 94 | GT New Horizons | https://wiki.gtnewhorizons.com/wiki/Beginner_Tips | Obsidian needs a steel pickaxe at full mining level; slabs need a saw; a saw doubles planks and sticks per log | mine/craft | tool tier/tool in grid | no drop / fewer planks | wood-diamond | 1-5 | verified |
| 95 | GT New Horizons | https://wiki.gtnewhorizons.com/wiki/Beginner_Tips | Repeating the same food gives diminishing hunger returns (Spice of Life) | eat | recent food history | little hunger restored | any | 1-5 | verified |
| 96 | GT New Horizons | https://wiki.gtnewhorizons.com/wiki/Beginner_Tips | Coke oven stops when its by-product tank (creosote) is full | smelt | internal tank level | smelting stops | iron | 1-5 | verified |
| 97 | Better Than Wolves | https://wiki.btwce.com/view/Gloom | Gloom: standing at light level 0 gives staged penalties (mining and movement slow) then damage | mine/travel | light level | slow, then damage | any, bites underground | 1-5 | not verified (403; snippet) |
| 98 | Better Than Wolves | https://wiki.btwce.com/view/Beginner's_Guide | Coal torches are "crude torches" that burn out after 20 minutes | light | elapsed time | torch out | any | 1-5 | not verified (403; snippet) |
| 99 | Better Than Wolves | https://wiki.btwce.com/view/Hardcore_Modes | Hardcore Buckets: poured water is not a source block; it vanishes, and breaks torches/redstone it lands on | place water | - | no permanent water | iron/redstone | 1,3,5 | not verified (403; snippet) |
| 100 | Better Than Wolves | https://wiki.btwce.com/view/Beginner's_Guide | Hardcore Stratification: deeper stone strata need better pickaxes; an iron pickaxe cannot practically reach diamond depth | mine | depth + pickaxe tier | stone drops nothing/very slow | iron-diamond | 1-5 | not verified (403; snippet) |
| 101 | Better Than Wolves | https://wiki.btwce.com/view/Hardcore_Modes | Hardcore Bedding: beds neither skip the night nor set spawn | sleep | - | night not skipped | any | 1,3 | not verified (403; snippet) |
| 102 | Better Than Wolves | https://wiki.btwce.com/index.php?title=Bone_Meal | Hardcore Bonemeal: bone meal fertilizes soil only, no instant growth | plant | - | no instant growth | any | 1,3 | not verified (403; snippet) |
| 103 | Better Than Wolves | https://wiki.btwce.com/index.php?title=Hardcore_Hunger | Hardcore Hunger: hunger level gates actions and regeneration (half a heart per 30 s only when well fed) | eat | hunger level | penalties | any | 1,2,3,5 | not verified (403; snippet) |
| 104 | Realistic Torches | https://www.curseforge.com/minecraft/mc-mods/realistic-torches | Torches start unlit, need a matchbox/flint and steel, burn out after 60 real minutes, go out in rain; glowstone makes a permanent torch | light | time, rain, igniter | torch out | any (glowstone = late fix) | 1-5 | not verified (snippet) |
| 105 | Rough Tweaks | https://www.curseforge.com/minecraft/mc-mods/rough-tweaks | No natural regeneration; sleeping heals 1 heart | eat/sleep | - | health does not return | any | 1,3 | not verified (snippet) |
| 106 | The Long Dark | https://thelongdark.fandom.com/wiki/Weather | High wind blows out a fire unless it is on the lee side within 2 m of a solid object; in wind, fuel beyond 10 minutes of burn time is wasted | light | wind direction, adjacent solid object | fire out | any | 1-5 | not verified (402; snippet) |
| 107 | Pyrotech | https://pyrotech.readthedocs.io/en/stable/changelog/ | Drying rack speed is near zero (0.25) while raining in a humid biome | craft (dry) | rain + biome humidity | drying stalls | wood | 1-5 | not verified (snippet) |
| 108 | Charcoal Pit mod | https://www.curseforge.com/minecraft/mc-mods/charcoal-pit | Rain puts out the kiln | smelt | rain + sky | firing stops | stone | 1-5 | not verified (snippet) |
| 109 | EnviroMine Lite | https://www.curseforge.com/minecraft/mc-mods/enviromine-lite | Sanity drains when light is below level 8 | mine | light level | hallucination penalties | any | 1,2,5 | not verified (snippet) |

Totals: 109 rules; 96 read on an opened page (rows 1-96), 13 from search snippets only (rows 97-109).
Sources with at least one opened page: TerraFirmaCraft, Vintage Story, Valheim (guide sites, not the wiki), Don't Starve, Tough As Nails, Serene Seasons, EnviroMine, GT New Horizons (8). Snippet-only: Better Than Wolves, Realistic Torches, Rough Tweaks, The Long Dark, Pyrotech, Charcoal Pit, EnviroMine Lite (7).

## (a) 20 best rules for criteria 1-5

LATE = bites at iron or later.

1. #1 TFC forge chimney / sky access - LATE. Furnace silently does nothing; cause is the block above, not fuel or ore.
2. #37 VS fuel temperature ceiling - LATE. Ore never melts with wood; agent blames the ore or the furnace, the cause is the fuel.
3. #67 Valheim smoke blockage stops smelter - LATE. Same furnace works outdoors and stops indoors; ventilation is the hidden variable.
4. #89 EnviroMine air quality - LATE. Torches and furnaces placed to help mining cause the mining slowdown; depth changes at the same time.
5. #44 / #2 forge without bellows reaches 60% - LATE. Fuel is right, device is right, still too cold.
6. #45 / #5 metal workable only while hot - LATE (tools, armor). Crafting fails as a function of time since heating.
7. #4 TFC anvil tier - LATE. Crafting station material gates which metal can be worked.
8. #49 VS refractory wear - LATE. Furnace that worked last time refuses now because a block wore out.
9. #76 Valheim metal cannot pass a portal - LATE. Travel fails depending on inventory contents.
10. #92 GTNH rain destroys an uncovered machine - LATE (redstone stage). Weather + sky access.
11. #14 TFC ore degrades in a collapse - LATE. Yield depends on how the surrounding rock was mined.
12. #34 VS rain resets the pit kiln. Weather + roof; progress loss is total, so timing confounds.
13. #42 VS charcoal pit must be sealed in 30 s with non-flammable blocks. Three joint conditions (gap, material, timing).
14. #68 Valheim workbench needs a roof (floor piece does not count). Crafting refused by something above the player.
15. #71 Valheim fire: no vent gives smoke damage, open shaft lets rain in. Two opposing failure causes.
16. #72 Valheim sleep needs roof + fire + dry + time. Five joint conditions, each observable.
17. #57 / #23 farmland water geometry and block under farmland. Water is present yet the crop fails.
18. #88 Serene Seasons out-of-season crops, fixed by glass above or by depth. Season is slow to observe, so the guess goes to light or water.
19. #79 Don't Starve wet tools slip. Tool failure caused by the player state, not the tool or the block.
20. #51 / #52 VS cellar and room detection. Effect silently absent because of one non-sealing block or a wooden door.

Runner-ups: #77 rain speeds fuel burn, #31 torch out when swimming, #21 wooden bucket, #15 sliding soil, #60 prospecting pick drops nothing, #86 altitude temperature (LATE, deep mining), #100 BTW stratification (LATE, not verified).

## (b) Pages that could not be opened

- wiki.btwce.com (root, /view/Hardcore_Modes, /view/Beginner's_Guide): HTTP 403. forum.btwce.com: 403. BTW rows are from search snippets only.
- web.archive.org copies of the BTW wiki and The Long Dark wiki: fetch blocked in this session (not attempted further).
- valheim.fandom.com (402) and valheim.wiki.gg (401): Valheim rows come from guide sites instead.
- thelongdark.fandom.com (402), thelongdark.wiki.gg (401).
- wiki.vintagestory.at/Cave-in, /Cave-ins, /Fire: 404 (no rule on VS cave-ins or fire spread pages was read).
- TerraFirmaGreg Field Guide (terrafirmagreg-team.github.io/Field-Guide-Modern): pages open but show untranslated keys, no rule text.
- github-wiki-see.page for ToughAsNails/Thirst and SereneSeasons: timed out (the github.com wiki pages opened instead).
- modrinth.com/mod/realistic-torches-reborn: project not found. CurseForge pages (Realistic Torches, Rough Tweaks, Charcoal Pit, EnviroMine Lite) not opened.
- pyrotech.readthedocs.io: index opened, no gameplay rule text on it; guidebook pages not found.
- Not searched at all: Simple Difficulty, First Aid, Level Up Reloaded, Primal Core, Realistic Block Physics, Survivalist, Immersive Craft, Horse Power, SevTech Ages, Hardcore Darkness, Weather Storms & Tornadoes, Terraria, Subnautica.
