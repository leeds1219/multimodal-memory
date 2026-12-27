# 현황 (서버 세션이 이어 씀; 시각은 서버 시각 UTC, KST = UTC + 9)

단계: **1 정리** → 2 조사와 환경 구현 → 3 디버깅 → 4 본 실험.
이 파일이 12-23부터의 상태 문서입니다. 12-21~23의 긴 기록은 NAS의 `run_data/state/TABLES_1221.md`(보관, 사본 `/home/rag/scratch/mm_work/docs/`)에 있습니다.

## 한 일 (12-23)

- 07:45 GitHub 백업. 서버에만 있던 커밋 24개 + commit 안 된 변경 97개 파일을 그대로 올림(`795181f`). 결과, 로그, run_data, `env.yaml`은 넣지 않음. 토큰 문자열 검색: 없음. 500KB 넘는 파일: 없음.
- 07:47 dev를 main에 합침(PR #4, 강제 push 없음). GitHub main = `a61e33c`, 내용은 `795181f`와 같음. `origin/dev`가 main에 다 들어간 것을 확인한 뒤 dev를 지움(사용자 승인). 옛 코드는 tag `old-code-1223`.
- 작업 위치: `/home/rag/scratch/mm_work/multimodal-memory`(로컬 디스크, main). 문서 사본: `/home/rag/scratch/mm_work/docs/`(HANDOFF, 규칙 파일 셋, TABLES, STORY).
- 08:10 실행 경로를 `paths.PYTHON` 한 곳으로 모음. 규칙 문서 다섯을 `docs/rules/`에 넣음.
- 08:20 게임 안 확인이 로컬에서 돎: `multi_mine` 25/26(남은 1개는 이전부터 알던 확인 스크립트 쪽 문제). 시뮬레이터 하나, 약 9분, 부하 변화 없음(다른 사람의 부하 약 11).
- 09:05 게임 설정을 world 설정의 `game:` 블록으로 구현(`setup/world_start.py`). 규칙 없는 표준 world `configs/worlds/standard.yaml`에서 게임 안 확인 3/3: 인벤토리 유지 끔, 낮밤 흐름, 날씨 흐름, 몬스터 안 생김, 주변 128칸에 몬스터 없음, 동물은 남음, night vision 없음, 즉시 부활 유지. **아직 게임 안에서 확인 못 한 것**: 숨은 광석 끔과 곡괭이 자동 선택 끔(agent가 도는 에피소드에서만 보임).
- 09:05 저장 지점에서 다시 시작할 때 시각을 0으로 되돌리던 줄을 `game:`이 있는 world에서는 뺌(낮밤이 흐르면 다시 시작한 에피소드의 시각이 틀어짐).
- 규칙 추리기(B1): 352행 → 묶음 48개 → 여섯 기준을 지나는 후보 13개, 하나만 걸리는 것 17개. `docs/rules/rules_shortlist.md`.
- 11:20 [30분 점검] 세션이 한 번 끊겨 새 세션이 이어받음. 돌고 있는 것: `d1_standard_nm`(표준 environment, 기억 없음; 끝난 13개 모두 성공, 나무 10 + 돌 3). rule 부품 10개와 후보 environment 7개를 `setup/compose_envs.py`로 생성(설정 + 사람이 쓴 world knowledge). 게임 안 확인은 `smelter`, `long_chain`부터 시작(`run_data/state/worlds_check/*_1223a`). 옛 `multi_*` 실행의 시뮬레이터 3개가 남아 있음(그대로 둠). `mm_work/multimodal-memory`의 이름 바꾸기(step→tick, turn→step; 116개 파일)는 commit 안 된 채로 멈춰 둠.

- 12:20 [30분 점검] LLM 실험 없음(고치는 중). 게임 안 확인: `standard_n1_v2` 5/5, `mine_smelt_v2` 17/20(rule과 게임 설정은 통과; 낮밤 읽기 고침 확인). 남은 3개는 새 명령: `place`가 '사용' 키가 막혀 안 놓이던 것을 고침(횃불은 놓임), 통나무 놓기와 agent의 제련 명령은 확인장을 비우고 다시 확인 중(`mine_smelt_v2_e`). `scripts/batch.sh` 추가(배치를 tag의 코드 사본에서 돌림; 아직 안 돌려 봄).

- 12:45 `mine_smelt_v2` 게임 안 확인 21/21(`worlds_check/mine_smelt_v2_f`): rule 넷, 게임 설정, agent의 명령(통나무 놓기, 횃불 놓고 제련, 연료 지정, 실패한 제련 뒤 화로와 재료가 돌아옴). `standard_n1_v2` 5/5. 체크리스트 1, 6, 7, 9, 14 통과. 세 행 점검 `s2`를 배치 폴더에서 시작.

- 12:50 [30분 점검] 세 행 점검 `s2` 도는 중(tag `batch-1223-s2`, 폴더 `/home/rag/scratch/mm_work/batches/1223-s2`; 행: `s2_standard_nm`(`standard_n1_v2`), `s2_mine_smelt_nm`, `s2_mine_smelt_hw`(`mine_smelt_v2`); task 10개, seed offset 0, 행마다 5개 동시). 시작 5분, 끝난 것 없음, 죽은 것 없음. 첫 에피소드에서 확인: `[game] in effect: hidden_ore=False auto_pickaxe=off obs=full`, 용암 제거 스위치 없음, 프롬프트에 `place`와 `smelt ... fuel`, 고친 머리말, 넓힌 상태 줄. 알려진 작은 것: 상태 줄의 Sky light가 0~1 단위(다음 배치 전에 표시 고침).

- 13:25 [30분 점검] `s2` 30분째. **`mine_smelt_v2`의 두 행을 멈춤**(13:22): 사람이 쓴 world knowledge 행이 나무 단계를 지난 3개 에피소드 모두 석탄을 찾느라 130~220턴을 씀(돌 칼처럼 제련이 없는 task에서도 계획에 석탄과 횃불을 넣음). 원인: FLAME(화로 옆의 불) → 첫 횃불에 석탄이 필요. rule을 알아도 석탄을 못 찾아 막히므로 environment로 맞지 않음. FLAME을 뺀 `prop_wear_fuel`(CAVE + WEAR + FUEL; 숯으로 넘어갈 수 있음)로 다시 구성, 게임 안 확인 중. 그 전의 결과(돌 곡괭이 `o1_stone_01`): 표준 게임 기억 없음 성공, `mine_smelt_v2` 기억 없음 실패(C1 11회, W1 35회), 사람이 쓴 world knowledge 성공. 표준 게임 행(`s2_standard_nm`)은 계속 돎: 실제 게임(숨은 광석 없음, 광석 1배)에서 철 이후가 풀리는지 재는 기준. 시작 때 죽은 에피소드 2개는 자동으로 다시 돎.

- 13:52 [30분 점검] 정정: 13:25 줄의 "3개 에피소드 모두"에서 `o1_stone_08`은 돌 칼이 아니라 **횃불 만들기** task라 석탄을 찾는 것이 task 자체의 요구였음. FLAME 때문에 석탄을 찾아 헤맨 것은 철 곡괭이와 금 주괴 task 2개 중 2개. 결론(FLAME을 뺌)은 그대로. `prop_wear_fuel` 게임 안 확인 16/16(`worlds_check/prop_wear_fuel_a`). `s3`(`prop_wear_fuel`의 기억 없음 / 사람이 쓴 world knowledge)를 배치 폴더 `1223-s3`에서 시작. 표준 게임 행(`s2_standard_nm`, 실제 게임, 광석 1배, 숨은 광석 없음) 중간 결과: 돌 곡괭이 성공, 횃불 실패(석탄을 못 찾음), 철 곡괭이 실패(연료로 석탄을 찾다 시간 초과), 철 조각 성공, redstone 2개 모두 성공, gold와 diamond는 도는 중.

- 14:20 [30분 점검] `s3`(`prop_wear_fuel`, tag `batch-1223-s3`) 30분째, 죽은 것 없음. 끝난 것: 횃불(`o1_stone_08`) 기억 없음 실패(C1 5회, W1 49회); 돌 곡괭이(`o1_stone_01`) 사람이 쓴 world knowledge 성공. 도는 것: 기억 없음 행 4개가 모두 돌 얻기 단계(subgoal 5)에서 C1 8~15회, W1 44~50회로 멈춰 있음; 사람이 쓴 world knowledge 행은 `place`로 받침을 놓고 닳은 곡괭이를 새로 만들어 진행 중(철 곡괭이 task는 subgoal 9). 표준 게임 행(`s2`): 6개 끝(성공 4: 돌 곡괭이, 철 조각, redstone 2개; 실패 2: 횃불, 철 곡괭이, 둘 다 석탄을 못 찾음), gold 2개와 diamond 2개는 도는 중.

- 14:55 [30분 점검] **`s3` 두 행을 멈춤**(14:52, 끝난 것: 기억 없음 4개 모두 실패(돌 곡괭이, 횃불, 철 곡괭이, 철 조각; C1 5~31회, W1 49~92회), 사람이 쓴 world knowledge 4개 중 성공 1(돌 곡괭이), 실패 3). 실패 3의 원인이 rule이 아니라 명령: (1) `place`가 굴 끝(바로 앞이 벽)에서 안 놓임: 한 에피소드 11번 중 9번 실패. (2) `craft`가 굴 안에서 작업대를 못 놓음: 공개된 helper는 뛰어서 발밑에 놓고, 못 뛰면 곡괭이로 천장을 팜(닳은 곡괭이로는 안 파이고, 받침 없이 파면 무너짐) → 화면이 안 열린 채 진행해 "fail for unkown reason", 한 번에 약 630 step, 한 에피소드에서 5번. (3) `smelt`에 들어갈 것(oak_log)을 적으면 `FileNotFoundError`만 나옴. 고침: 작업대, 화로, 블록을 모두 앞 바닥에 놓음(앞이 막히면 두 걸음 물러서서, 그래도 안 되면 뒤쪽 바닥에), 화면이 안 열리면 바로 실패로 알림, smelt는 나올 것을 적으라고 알림. 굴 끝에서 하는 확인 넷을 추가(`arena: tunnel`). 게임 안 확인 `prop_wear_fuel_b` 도는 중. 표준 게임 행의 남은 4개(gold, diamond)는 예전 명령으로 끝까지 둠(광석을 찾는지 보는 용도; 표에는 안 씀).

- 15:15 `prop_wear_fuel` 게임 안 확인 21/21(`worlds_check/prop_wear_fuel_b`; 굴 끝에서 통나무 놓기, 제작(작업대 돌아옴), 제련(화로 돌아옴) 포함). 세 행 `s4`를 배치 폴더 `1223-s4`에서 시작: `s4_standard_nm`(`standard_n1_v2`), `s4_pwf_nm`, `s4_pwf_hw`(`prop_wear_fuel`). 세 행 모두 같은 commit의 고친 명령.

- 15:20 [30분 점검] `s4` 시작 5분: 세 행 15개 도는 중, 끝난 것 1(표준 게임 돌 곡괭이 성공), 시작 때 죽은 것 1(자동으로 다시 돎). 명령: `craft` 50번 성공, 실패 3(놓을 자리 없음 2, 작업대는 놓였는데 화면이 안 열림 1; 셋 다 작업대는 돌아왔고 다음 시도에 성공). 다음 배치 전에 볼 것: 화면이 안 열릴 때 시선을 바꿔 다시 누르기. `s2` 표준 게임(예전 명령): gold 곡괭이(`o1_gold_01`) 36000 step 시간 초과 실패, 나머지 3개 도는 중.

- 15:50 [30분 점검] `s4` 35분째, 죽은 것 없음(시작 때 1개는 다시 돎). 끝난 것 6: 표준 게임 기억 없음 성공 3(돌 곡괭이, 횃불, 철 조각); `prop_wear_fuel` 기억 없음 실패 2(돌 곡괭이 C1 14/W1 54, 횃불 C1 3/W1 23); 사람이 쓴 world knowledge 성공 1(돌 곡괭이). 도는 것: 기억 없음 행은 돌 얻기 단계(subgoal 4~5)에 멈춤, 사람이 쓴 world knowledge 행은 철 곡괭이 task subgoal 9, 금 주괴 task subgoal 10. 명령(사람이 쓴 world knowledge 행): `place` 성공 19/실패 7(자리 없음), `craft` 성공 47/자리 없음 7, `smelt` 성공 2(그중 1번은 화로를 제때 못 부숴 앞에 남음). 굴 안 630 step 낭비는 없어짐. `s2`(예전 명령) 남은 3개 도는 중.

- 16:25 [30분 점검] `s4` 65분째, 죽은 것 없음. 끝난 것 12: 표준 게임 기억 없음 성공 3(돌 곡괭이, 횃불, 철 조각)/실패 1(철 곡괭이: 석탄을 찾다 시간 초과); `prop_wear_fuel` 기억 없음 실패 4/4(C1 3~20회, W1 23~93회); 사람이 쓴 world knowledge 성공 2(돌 곡괭이, 횃불)/실패 2(철 곡괭이, 철 조각). **철 task 2개의 실패 원인은 시간**: 철 곡괭이는 12000 step이 끝날 때 철광석 3개를 들고 제련하던 중, 철 조각은 받침으로 쓸 통나무를 다시 구하러 가던 중. 12000 step 중 `craft`가 3900~5000 step(작업대를 놓고 거두는 제작 1번에 약 375 step). 제한 시간은 Optimus-1의 것(돌 6분, 철 10분, 그 뒤 30분)이라 맞지 않음. 스스로 정한 것: `MM_TIME_SCALE`(제한 시간 배수)를 넣고, 철 task 2개만 세 행에서 2배(24000 step)로 재는 `s5`를 검(6 에피소드, 예상 $15 이하). `s4`의 gold, redstone, diamond는 그대로 돎.

- 16:55 [30분 점검] 비용: 오늘 `s2`~`s5` 합계 약 $118(끝난 것 $51, 도는 중이거나 멈춘 것 $67). 시간 초과까지 가는 gold 이후 에피소드가 하나에 $5.5~7.9. 스스로 정한 것: `s4_pwf_nm`의 남은 5개(gold 2, redstone 2, diamond 1; 모두 돌 얻기 단계에서 W1 80~198회로 멈춰 있어 결과가 정해짐)와 `s2`의 마지막 1개(예전 명령, 표에 안 씀)를 멈춤. 계속 도는 것: `s4_standard_nm`과 `s4_pwf_hw`의 gold, redstone, diamond(각 5개), `s5`(철 2개, 제한 시간 2배). `s5` 중간: 표준 게임 기억 없음은 철 곡괭이(10571 step), 철 조각(8585 step) 모두 성공; 사람이 쓴 world knowledge 행은 6000~7000 step에 subgoal 8~9. `s2` 표준 게임(예전 명령) 최종: gold 2개와 diamond 1개 모두 36000 step 시간 초과.

- 17:20 [30분 점검] 도는 것 14: `s4_standard_nm` 5(gold 2 약 29000 step, redstone_01 23880, diamond 2), `s4_pwf_hw` 5(gold 2 약 20500 step subgoal 9~10, redstone 2, diamond_05 subgoal 9), `s5` 4(철, 제한 시간 2배). 지난 30분에 끝난 것 1: 표준 게임 기억 없음 redstone_03 성공(18584 step, $3.85). `s5` 중간(12000 step 근처): `prop_wear_fuel` 기억 없음 2개는 돌 얻기 단계(subgoal 5)에 W1 96회로 멈춤; 사람이 쓴 world knowledge는 철 곡괭이 task subgoal 9(철광석), 철 조각 task subgoal 8. 죽은 것 없음(redstone_01의 시작 때 1번은 다시 돎).

- 17:55 [30분 점검] **`prop_wear_fuel`의 남은 행을 모두 멈춤**(`s4_pwf_hw` 5개, `s5_pwf_hw` 2개, `s5_pwf_nm` 2개). 원인: 사람이 쓴 world knowledge 행이 rule이 아니라 **철광석 찾기**에서 멈춤(금 주괴 task는 5085 step부터 23600 step까지 철광석 단계, 굴을 파서 cobblestone 43개를 얻는 동안 철광석 0; `s5` 철 2개도 5100~5500 step부터 같은 단계). 표준 게임 기억 없음 행(rule 없음)도 step의 64~91%를 광석 찾기에 씀(금 주괴 성공 33025 step 중 28768; redstone_03 성공 18304 중 13850; 철 2개는 제한 시간 2배에서 성공, 69%). 실제 게임 그대로(광석 1배, 숨은 광석 없음)에서는 광석 찾기가 병목이라 rule을 아는지 여부가 gold 이후 결과를 가르지 못함 → 이 설정은 주장을 보이기에 맞지 않음. 스스로 정한 것(재는 용도, $15 이하): 광석 수 3배, 6배의 표준 게임에서 철 곡괭이와 금 주괴 task를 기억 없음으로 1번씩 도는 `s6`. 사용자 결정이 필요한 것: 광석을 찾기 쉽게 하는 방법(광석 수 배수 / 굴 안에서 시작 / 숨은 광석)과 실제 게임에서 벗어나는 정도.

- 18:20 [30분 점검] 도는 것 6: `s4_standard_nm` 3(redstone_01 33628 step, diamond 2), `s6` 3. 끝난 것: `s4` 표준 게임 금 곡괭이(`o1_gold_01`) 36000 step 시간 초과($6.62); `s6` 광석 3배 철 곡괭이 성공(5408 step, $0.13; 1배에서는 10분 제한 2번 실패, 20분 제한에서 10571 step). `s6` 중간: 광석 3배 금 주괴는 6600 step 중 4228이 석탄 찾기, 6배 철 곡괭이는 8750 step 중 5674가 석탄 찾기, 6배 금 주괴는 7152 중 4364가 석탄 찾기 → 6배에서도 석탄 찾기가 김(표본 1개씩). 죽은 것: `s6`에서 시작 때 2번(다시 돎).

- 18:50 [30분 점검] 도는 것 2: `s4` diamond_05(27975 step), `s6` 광석 3배 금 주괴(17108 step, subgoal 12). 끝난 것: `s4` 표준 게임 redstone_01, diamond_01 시간 초과(36000 step; $7.42, $4.49); `s6` 광석 6배 금 주괴 성공(12184 step, $1.27; 1배는 33025 step), 6배 철 곡괭이 실패(12000 step 중 8904가 석탄 찾기). 읽기: 광석을 늘리면 철과 금은 빨리 찾음(6배 금 1523 step, 3배 금 5464 step; 철은 400 step 미만), 남는 것은 지표에서 석탄 찾기(계획이 연료로 석탄을 고름; 숯으로 하면 필요 없음). 스스로 정한 것: 광석 6배의 `prop_wear_fuel_n6`를 구성해 게임 안 확인 중; 통과하면 사람이 쓴 world knowledge 행만 철 곡괭이, 금 주괴, redstone 3개 task로 재 봄($20 이하).

- 19:05 `prop_wear_fuel_n6`(광석 6배) 게임 안 확인 21/21(`worlds_check/prop_wear_fuel_n6_a`). `s7`: 사람이 쓴 world knowledge 행, task 3개(철 곡괭이, 금 주괴, redstone_03), 제한 시간 2배, 배치 폴더 `1223-s7`. 재는 용도.

- 19:20 [30분 점검] 도는 것 5: `s7` 3(시작 12분, 4200~5000 step, 돌과 화로 단계; 죽은 것 없음), `s4` diamond_05(32025 step), `s6` 광석 3배 금 주괴(22138 step, 금 광석 단계). 지난 30분에 끝난 것 없음.

- 19:50 [30분 점검] 도는 것 5, 끝난 것 없음, 죽은 것 없음. `s7`(광석 6배, 사람이 쓴 world knowledge, 42분째): 세 task 모두 철광석 단계(8000~10500 step; 그 단계에 3100~3600 step째), 금 주괴 task는 철광석 맥 앞. 명령: `place` 성공 17/실패 1, `smelt` 성공 3(1번은 화로가 앞에 남음), `craft` 화면 안 열림 1. `s4` diamond_05 35545 step(곧 시간 초과), `s6` 광석 3배 금 주괴 28121 step(금 광석 단계).

- 20:20 [30분 점검] 도는 것 4, 죽은 것 없음. 끝난 것: `s4` 표준 게임 diamond_05 시간 초과(36000 step, $9.31) → `s4` 표준 게임(광석 1배, 기억 없음) 최종 10개 중 성공 5(돌 곡괭이, 횃불, 철 조각, 금 주괴, redstone_03), 실패 5(철 곡괭이, 금 곡괭이, redstone_01, diamond 2). `s7`(광석 6배, 사람이 쓴 world knowledge, 72분째): 세 task 모두 아직 철광석 단계(13300~14000 step 중 6800~8400 step을 이 단계에 씀); 금 주괴 task는 철광석 2개를 얻음(y=56), 나머지 둘은 0개(y=62, 67). rule은 지킴(W1 6~39, C1 1~3). `s6` 광석 3배 금 주괴 32656 step(금 광석 단계).

- 20:55 [30분 점검] `s6` 끝: 광석 3배 금 주괴 시간 초과(36000 step, $6.58; 금 광석 단계에서 끝남). `s7`(광석 6배, 사람이 쓴 world knowledge)의 금 주괴와 redstone_03을 멈춤(17000 step, 둘 다 철광석 단계에 10400~12100 step째; 제한 72000 step까지 두면 하나에 $10 이상), 철 곡괭이는 제한 시간(24000 step)까지 둠. **읽기**: 광석 6배에서도 rule을 아는 agent가 철광석을 못 얻음. 철광석 단계의 약 10000 step 중 `keys`가 7800~8900 step인데 공격은 1000~6000 step, 그동안 캔 블록은 2~9개 → 굴을 파 내려가지 않고 지표 근처(y 57~67) 굴을 걸어 다니며 찾음. 표준 게임 agent는 STEVE-1의 "dig down"으로 내려가 6배에서 철을 400 step 안에 찾았음. 즉 병목은 광석 수가 아니라 **받침 rule 아래에서 아래로 파 내려가는 방법**(받침을 놓아 가며 계단식으로 파기)을 이 agent가 명령으로 해내지 못하는 것. 오늘 비용 약 $185. 새 배치는 걸지 않음; 다음은 사용자와 정할 것: (1) 내려가는 수단(받침을 놓으며 파 내려가는 명령, 또는 사람이 쓴 world knowledge에 절차를 적기) (2) 광석 수 배수와 제한 시간 (3) 받침과 닳는 정도의 세기.

- 21:25 [30분 점검] 도는 것 1: `s7` 철 곡괭이(19860 step, 아직 철광석 단계). 스스로 정한 것(추천한 순서의 첫째, $15 이하): 사람이 쓴 world knowledge에 내려가는 절차 한 문장을 추가(받침을 놓고 계단식으로 직접 파 내려감, 세 칸마다 통나무, STEVE-1로 파지 않음, 광석별 높이). world 설정과 jar는 그대로(sha256 같음). `s8`: 광석 6배, 사람이 쓴 world knowledge, 철 곡괭이와 금 주괴, 제한 시간 2배.

- 21:50 [30분 점검] 도는 것 3, 끝난 것 없음, 죽은 것 없음. `s7` 철 곡괭이 22710/24000 step, 여전히 철광석 단계. `s8`(내려가는 절차 추가, 25분째, 약 8000 step): 철 곡괭이 task는 화로 단계, 금 주괴 task는 아직 돌 얻기 단계; 두 에피소드 모두 돌 얻기에 4450~4600 step(닳은 나무 곡괭이를 바꿔 가며 캠; W1 9~14회). 아직 내려가는 단계 전이라 절차의 효과는 다음 점검에서 봄. 볼 것: 닳는 속도(나무 곡괭이 약 5블록)가 돌 단계부터 시간을 많이 씀.

- 22:20 [30분 점검] 도는 것 2(`s8`), 죽은 것 없음. 끝난 것: `s7` 철 곡괭이(절차 없음) 시간 초과(24000 step, $8.18; 철광석 0). `s8`(내려가는 절차 있음, 55분째): 금 주괴 task는 y 65→50으로 파 내려가 철광석 단계 1847 step에 철광석 4개를 얻고 숯 단계(13022 step); 철 곡괭이 task는 y 66→58, 철광석 단계 4578 step째, 아직 0개(14150 step). 절차 한 문장으로 `s7`의 걸어 다니기는 사라짐. 돌 얻기는 4450~6640 step(닳는 곡괭이 교체).

- 22:50 [30분 점검] 도는 것 1. 끝난 것: **`s8` 철 곡괭이 성공**(광석 6배, 내려가는 절차를 넣은 사람이 쓴 world knowledge; 19290/24000 step, $3.36; y 66→51; C1 8회, W1 47회; 철광석 단계 8256 step). 같은 조건에서 절차 없는 `s7`은 24000 step 실패, 기억 없음(`s5`, 광석 1배)은 돌 단계에서 멈춤. `s8` 금 주괴: 철 주괴 3개까지 옴(18311 step), 철 곡괭이에 쓸 막대가 없어 나무를 구하러 가는 중. 고칠 것(다음 배치 전): 제련 뒤 화로를 제때 못 부숴 앞에 남으면 agent가 화로를 잃고 `smelt`가 6번 'missing furnace'로 실패함 → 부수는 시간을 늘리거나 다음 `smelt`가 앞에 있는 화로를 쓰게.

- 23:25 [30분 점검] `s8` 금 주괴를 멈춤(22724 step; 철 주괴 3개까지 만든 뒤 막대가 없어 y=50에서 9000 step 동안 지표로 나가는 길을 찾음; 제한 72000 step). 지금 도는 LLM 실험 없음. 오늘 비용 $194. 화로 부수기 수정(`55762d0`)의 게임 안 확인 `prop_wear_fuel_n6_b` 도는 중.
  **오늘 점검의 결과(한 seed, task 10개 이하, 재는 용도)**
  - 실제 게임 그대로(광석 1배, 기억 없음, `s4`): 10개 중 성공 5(돌 곡괭이, 횃불, 철 조각, 금 주괴, redstone_03). step의 64~91%가 광석 찾기. 철 2개는 제한 시간 2배에서 성공(`s5`).
  - `prop_wear_fuel`(받침 + 닳는 도구 + 연료), 기억 없음: 끝난 6개 모두 실패(`s4` 4개, `s3` 포함), 모두 돌 얻기 단계에서 멈춤(C1 3~37회, W1 23~198회). 제한 시간 2배에서도 같음(`s5`).
  - 사람이 쓴 world knowledge: 돌 곡괭이, 횃불 성공(광석 1배). 철 이후는 광석 1배, 6배 모두 철광석을 못 얻음(`s4`, `s5`, `s7`) → 내려가는 절차 한 문장을 넣자 광석 6배, 제한 시간 2배에서 철 곡괭이 성공(`s8`, 19290 step).
  - 남은 문제: (a) 닳는 속도 때문에 돌 얻기에 4450~6640 step (b) 나무가 떨어지면 지하에서 못 나옴(금 주괴) (c) gold 이후 task를 rule을 아는 agent가 푼 예가 아직 없음 (d) 기억 없음 행이 돌 단계에서 멈추므로 "쉬운 단계에서 배우고 어려운 단계에서 쓴다"의 구분이 생기지 않음: 모든 rule이 돌 단계에서 이미 걸림.

- 23:50 [30분 점검] 도는 것 없음. 화로 부수기 수정의 게임 안 확인 `prop_wear_fuel_n6_b` 21/21(기존 동작 유지 확인; 닳은 곡괭이로 부수는 경우는 확인 항목에 없음). 새 배치는 사용자 결정 뒤: (1) 광석 6배, 제한 시간 2배를 쓸지 (2) rule의 세기와 걸리는 단계. 오늘 비용 $194.

- 12-24 00:20 [30분 점검] 도는 것 없음, 바뀐 것 없음. 사용자 결정 대기(광석 배수와 제한 시간; rule의 세기와 걸리는 단계).

- 12-24 [사용자 결정] **광석 6배로 한다.** `compose_envs.py --ore`의 기본값을 6으로 바꿈. 아직 정해지지 않은 것: 제한 시간 배수, rule의 세기와 걸리는 단계. 다음: `standard_n6_v2` 게임 안 확인(오늘 고친 명령으로는 아직 안 돌림) → 통과하면 표준 게임 기억 없음 행을 광석 6배에서 남은 8개 task로 돌려 기준을 채움(철 곡괭이, 금 주괴는 `s6`에 있음).

- 12-24 [사용자] 설정 결정은 기다리지 말고 소량으로 해 보고 괜찮으면 진행. 제한 시간은 world마다 다르게 둬도 됨(재 보고 그 world에서 늘림).
- 12-24 스스로 정한 것: (1) `prop_slowwear_fuel` = CAVE + WEAR3(닳는 속도 3/8; 나무 곡괭이 약 18블록, 돌 약 39, 철 약 75에서 1/10 속도) + FUEL, 광석 6배. (2) world별 제한 시간: 설정 파일의 `time_limit_times`(기본 1), `batch.sh`가 읽음. (3) 사람이 쓴 world knowledge의 나무 문장을 고침(통나무 12개 이상, 놓은 통나무 다시 캐기, 계단으로 올라가기). 게임 안 확인: `standard_n6_v2_a` 5/5, `prop_slowwear_fuel_a` 22/22. 소량 점검 `s9`: 사람이 쓴 world knowledge 3개(철 곡괭이, 금 주괴, diamond_05; 재는 용도로 제한 2배), 기억 없음 2개(돌 곡괭이, 철 곡괭이; 1배).

- 12-24 01:20 [30분 점검] `s9` 5개 도는 중(8분째, 3000~4000 step), 끝난 것 없음, 죽은 것 없음. 사람이 쓴 world knowledge 3개: 통나무 11~15개를 모은 뒤 받침을 놓고 계단을 파기 시작(돌 얻기 단계; C1 0~1회). 기억 없음 2개: 돌 얻기 단계에서 cobblestone 0, gravel 5~7(C1 6~8회, 곡괭이가 닳아 W1 10~11회). 명령 실패 없음.

- 12-24 01:50 [30분 점검] `s9` 4개 도는 중(38분째), 죽은 것 없음, 명령 실패 없음. 끝난 것 1: 기억 없음 돌 곡괭이 실패(7200 step; cobblestone 0, gravel 14; C1 14회, W1 45회). 기억 없음 철 곡괭이도 9623 step에 돌 얻기 단계(gravel 10). 사람이 쓴 world knowledge 3개는 모두 철광석 단계(8400~10000 step): 돌 얻기 2700~5200 step(어제 4450~6640), 금 주괴 task는 y 64→55에서 철광석 2개, diamond task는 y 81→70, 철 곡괭이 task는 y 69→59.

- 12-24 02:20 [30분 점검] 도는 것 15: `s9` 11개(같은 배치 폴더에 사람이 쓴 world knowledge 7개, 기억 없음 2개를 02:05에 더 검), 지하에서 나오기 확인 `out` 4개(tag `batch-1224-out`). [사용자] 비용 한도 없음(다시 확인). 끝난 것: `s9` 기억 없음 돌 곡괭이, 철 곡괭이 실패(돌 0개, 자갈 11~14개; C1 14~15회); 사람이 쓴 world knowledge 돌 곡괭이 성공(3676 step). 도는 것: 금 주괴 15686 step(금 광석 단계, 철 곡괭이 만듦), diamond_05 12992 step, 철 곡괭이 11246 step(철광석 단계). `out` 중간: 계단 맨 밑에서 시작하면 두 행 모두 2턴(약 200 step)에 y 55~58 → 73으로 올라와 나무로 감. 막힌 방에서 시작하는 것은 막 시작(계획이 흙을 더 모으려 함).

- 12-24 03:05 [30분 점검] 도는 것: runner 9, 에피소드 약 22(`s9` 7, `out` 막힌 방 2, STEVE-1 없이 1, `s10` 12) + 게임 안 확인 1(`flame_probe`). [사용자] world 일곱 개를 전부 확인하라(하나만 좁혀 본 것을 지적); 실제 datapack을 쓰라는 12-23 지시를 따르지 않고 rule을 다시 구현한 것을 지적; 버전 올리기는 rule 15개 중 2개만 얻으므로 "굳이"; 실행 파일 규칙은 풀어도 됨(중요하지 않음). 한 것: (1) 일곱 world 게임 안 확인(광석 6배): `hard_rock` 17/17, `flint_age` 19/19 → `s10`(tag `batch-1224-s10`)으로 기억 없음 2 + 사람이 쓴 world knowledge 4씩 검. 나머지 다섯은 실패 1~3개: DEEP rule이 안 걸리고 있었음(`@a[y=0,dy=28]`가 명령 위치의 1칸 기둥만 봄 → `as @a at @s if entity @s[…]`로 고침), FLAME 확인의 횃불 위치가 옛 화로 위치 기준(확인을 고쳐 통과), 굴에서 횃불 뒤 제련 시 화로 자리 없음(`put_front`에 한 번 더 물러나기 추가, 확인 중). (2) `MM_NO_STEVE=1`(steve 명령 제외) 추가, `batch-1224-nosteve`: 사람이 쓴 world knowledge 돌 곡괭이 성공 6345 step(STEVE-1 있을 때 3676). (3) 최신 버전 시도(`/home/rag/scratch/mm_work/newver/`, LOG.md): MCP-Reborn 1.21.11 + 280줄 연결 코드로 키·화면·인벤토리·명령·datapack(원래 파일 교체 포함) 동작, CPU 렌더링 34~51 step/s; 본선은 1.16.5 유지. 결과: `s9` 기억 없음 4/4 실패(돌 2, 철 2), 사람이 쓴 world knowledge 돌 곡괭이 2/2, iron_13 성공(6492), iron_01은 19090 step째(1배 한도 12000 넘음), 금·레드스톤·다이아몬드 도는 중. `out`: 계단 2/2 성공(730, 1098 step); 막힌 방은 rule world의 사람이 쓴 world knowledge 행이 y 54 → 68까지 올라옴(도는 중), standard 기억 없음 행은 7579 step에 y 57.

- 12-24 03:20 [30분 점검] 도는 것: runner 8, 에피소드 약 20, 게임 안 확인 5(`long_chain`, `deep_mine`, `fading_fire`, `wet_season`, `prop_slowwear_fuel`의 `_1224b`). 굴에서 횃불 뒤 제련 확인 3/3 통과(`flame_probe2`). `smelter_1224b`는 reset에서 시뮬레이터 시간 초과로 죽음(확인 6개를 한꺼번에 띄운 부하; rule과 무관) → 다른 확인이 끝나면 다시. 결과: `out` 막힌 방 standard 기억 없음 실패(8000 step, y 54 → 57), rule world의 사람이 쓴 world knowledge 행은 도는 중(5563 step). `s10`: `flint_age` 사람이 쓴 world knowledge 돌 곡괭이 성공(3906 step). `hard_rock`(WEAR k=8) 사람이 쓴 world knowledge 돌 곡괭이는 8541 step째 돌 단계: 닳는 속도가 빠른 WEAR의 알려진 문제와 같은 모양. `s9` iron_01은 23095/24000 step.

- 12-24 03:50 [30분 점검] 도는 것: runner 9, 에피소드 약 24(`s9` 6, `s10` 4, `s11` 11, `out` 1) + 게임 안 확인 3(`smelter`, `long_chain`, `fading_fire`의 `_1224c`). 고친 것: `keys`의 pitch 회전이 90도에서 잘리던 것 → 180도(막힌 방에서 발밑 쌓기가 안 되던 원인); 확인 정의 2개(FLAME world의 제련 확인에 횃불 지급, BURN 확인 전 비 가라앉힘). 게임 안 확인 `_1224b`: `deep_mine` 25/25, `wet_season` 15/15, `prop_slowwear_fuel` 22/22 → `s11`(tag `batch-1224-s11`). 결과: **`out2`(고친 시선, 흙 없는 막힌 방) 2/2 성공: standard 기억 없음 1897 step, rule world 사람이 쓴 world knowledge 2332 step.** STEVE-1 없이: 돌 곡괭이 6345, 철 곡괭이(iron_01) 12139 step 성공. `s9` iron_01(STEVE-1 있음)은 24000 step 실패, iron_13 성공 6492. `s10` 기억 없음 4/4 실패(`hard_rock`, `flint_age`의 돌·철); 사람이 쓴 world knowledge: `hard_rock` 돌 9473, 철 10819 성공, `flint_age` 돌 3906, 철 16422 성공; 금·다이아몬드 도는 중. `s11` `wet_season` 기억 없음 돌 곡괭이 성공(2068 step): 이 world의 rule은 돌 단계를 막지 않음.

- 12-24 04:25 [30분 점검] `s9` iron_01(사람이 쓴 world knowledge, 24000 step 실패)의 기록에서 명령 결함 셋을 찾음: (가) 닳은 곡괭이면 제련 뒤 화로가 회수 안 됨(가져온 `return_furnace`가 8 step마다 끊어 캠; 2번 × 약 1000 step), (나) 앞에 남은 화로를 craft가 열어 철 주괴 1개가 들어감(`put_front`가 GUI가 열리면 놓인 것으로 봄), (다) 내려가는 계단 위에서 제작대 놓을 자리 없음(4번 × 약 420 step). 고침(`86946ea`): `break_furnace`를 attack 유지로 다시 씀, GUI만 열리면 닫고 다음 자리, pitch 78로 아래 계단에 놓기, 화로 회수 뒤 떨어진 것 줍기. 확인 추가: `arena: stairs` 제작, 화로를 앞에 둔 제작, `wooden_pickaxe{Damage:50}` 제련 → 3/3 통과(`helper_probe`; 고치기 전 코드로 실패하는지는 안 돌림). [스스로 정한 것] 결함이 있는 명령으로 돌던 `s11`의 사람이 쓴 world knowledge 행 8개와 `s12` 12개를 멈춤(04:22; 내 runner 266393, 266412, 283939, 283951, 283958, 283972와 그 에피소드, 포트 53000~56999의 STEVE-1 서버). 결과 폴더는 그대로 둠. 끝이 가까운 `s9`·`s10`(10개)은 끝까지 두되 철 이상 숫자는 근거로 쓰지 않음. 지금: 고친 명령으로 여섯 world 전체 게임 안 확인(`_1224e`) + `long_chain`·`smelter`(`_1224d`) 도는 중 → 통과하면 한 tag로 전 world를 다시 검. 끝난 것: `s10` `flint_age` 사람이 쓴 world knowledge 다이아몬드 성공(26600/72000 step); `s11` 기억 없음: `deep_mine` 돌·철 실패(C1 42~51회), `wet_season` 돌 성공·철 실패.

- 12-24 04:55 [30분 점검] 고친 명령으로 전체 게임 안 확인(`_1224e`): `prop_slowwear_fuel` 25/25, `hard_rock` 19/19, `flint_age` 19/19, `deep_mine` 27/27, `wet_season` 15/15, `fading_fire` 15/15. `smelter` 19/19(`_1224d`), `long_chain` 34/35(`_1224d`; 굴에서 횃불 뒤 제련: 화로는 놓였으나 화면이 안 열림; 마지막 고침 전 코드) → 둘 다 최종 코드로 다시 도는 중. 04:50 `s13`(tag `batch-1224-s13`) 시작: 여섯 world × 사람이 쓴 world knowledge 4 task(동시 3, `MM_TIME_SCALE=2`). 기억 없음 행은 옛 묶음 10개(`s9` 6, `s10` 4)가 끝나 자리가 나면 같은 tag로 검. 도는 것: runner 10, 옛 묶음 에피소드 9 + `s13` 18(막 시작).

- 12-24 05:20 [30분 점검] 도는 것: runner 10, 에피소드 약 26(`s13` 17, 옛 `s9` 4·`s10` 3) + 게임 안 확인 1(`long_chain_1224f`). `smelter` 최종 코드 19/19. `long_chain` 36/37(굴에서 횃불 뒤 제련: 화로는 횃불 옆에 놓였으나 pitch 60 고정으로 화면을 못 엶) → `open_checked`가 pitch 78/45/60으로 다시 열게 고침(아직 commit 전, 확인 중; `s13`에는 없음 → `smelter`·`long_chain`은 다음 tag). `s13` 중간: tracebacks 없음; `fading_fire` gold_05는 reset 시간 초과 3번으로 시작 못 함(18개를 한꺼번에 띄운 때) → 기억 없음 행 걸 때 다시. 명령 실패 22건 중 "no room" 15건: 대부분 agent가 1x1 수직 구멍이나 벽을 보고 선 경우(메시지대로 자리를 파서 다시 함). 남은 일: craft 실패 1번이 490 step, 성공도 약 350 step 드는 것 줄이기(다음 tag).

- 12-24 05:55 [30분 점검] `long_chain` 다시 36/37(같은 확인: 굴에서 횃불 뒤 제련, 화로 화면 안 열림) → 이 world는 보류, 에피소드 안 검. 다시 여는 수정은 commit(`smelter`는 이 수정이 든 tag `batch-1224-s14`로 05:25 검: 사람이 쓴 world knowledge 4, 기억 없음 2). [스스로 정한 것] 결함 있는 명령으로 돌던 옛 `s9`·`s10` 에피소드 9개(금·레드스톤·다이아몬드, 22000~46000 step째)를 05:52에 멈춤(내 runner 182607, 188407, 232918, 232937과 포트 44000~47999, 50000~51999의 STEVE-1 서버; 결과 폴더는 그대로). 자리가 나서 `s13` 기억 없음 행 12개(여섯 world × 돌·철)와 시작 못 했던 `fading_fire` gold_05를 검. `s13` 중간(사람이 쓴 world knowledge): 돌 곡괭이 성공 `fading_fire` 1613, `wet_season` 2638 step; `deep_mine` 돌 곡괭이는 10031 step째 진행 중; `wet_season` 철 task에서 B4(화로 옆 불) 81회.

- 12-24 06:35 [30분 점검] 도는 것: runner 13, 에피소드 약 25(`s13` 22, `s14` 3) + 게임 안 확인 1(`deep_mine_1224g`). `s13` 중간 — 기억 없음: `prop_slowwear_fuel` 돌 실패(C1 12, W1 51); `fading_fire` 돌 성공 4442, `wet_season` 돌 성공 3004, `smelter`(`s14`) 돌 성공 5657·철 실패: 이 셋은 rule이 돌 단계를 막지 않음. 사람이 쓴 world knowledge: 돌 성공 `prop_slowwear_fuel` 4332, `hard_rock` 6807, `flint_age` 6280, `fading_fire` 1613, `wet_season` 2638; 철 성공 `prop_slowwear_fuel` 12268, `flint_age` 11022; **실패 `deep_mine` 돌 14400(2배 한도), `fading_fire` 철 24000**. 문제: (1) `deep_mine` 돌: craft가 "fail for unkown reason" 8번 — 앞선 명령이 화면(제작대/인벤토리)을 연 채 끝나 다음 craft가 다른 화면에서 클릭한 것으로 봄(53턴에 agent가 "crafting table GUI is currently open"이라 적음; 죽어서 인벤토리도 잃음) → 명령 시작·끝에 화면을 닫는 `close_gui` 추가(commit 전, `deep_mine` 게임 안 확인 중). (2) `s14` `smelter` iron_01·diamond_05와 `s13` `fading_fire` gold_05가 reset 시간 초과로 시작 못 함. (3) `wet_season` 철: B4 165회(지표에서 횃불 옆 제련이 실패; 비가 횃불을 끄는 rule과 겹친 것으로 보임, 확인 필요).

- 12-24 06:50 [30분 점검] `close_gui` commit(`631e6ac`), `deep_mine` 게임 안 확인 27/27(`_1224g`). [스스로 정한 것] 옛 코드의 `s13` `deep_mine` 사람이 쓴 world knowledge 3개를 멈추고(06:40, 내 것) tag `batch-1224-s15`로 `deep_mine` 4 task와 시작 못 했던 `smelter` iron_01·diamond_05를 검. `fading_fire` gold_05는 order 이름을 바꿔(`…gold_05b`) 다시 검(앞의 다시 걸기는 결과 폴더가 있어 건너뜀). 도는 것: runner 9, 에피소드 약 19. `s13` 기억 없음 12개 끝: 돌 곡괭이 실패 `prop_slowwear_fuel`, `hard_rock`, `flint_age`, `deep_mine`; 성공 `fading_fire` 4442, `wet_season` 3004 (+`s14` `smelter` 5657). 철 곡괭이는 일곱 world 모두 실패(standard world의 기억 없음도 1배 한도에서 철은 실패한 적이 있어 이것만으로는 rule 탓이라 못 함). 사람이 쓴 world knowledge 새로 끝난 것: `hard_rock` 철 성공 22703/24000. 볼 것: `smelter` 돌 곡괭이 13175 step째(W1 91) — WEAR(k=8)를 쓰는 world(`hard_rock`, `smelter`, `flint_age`)는 닳는 속도가 빠름; WEAR3로 바꿀지 다음 묶음에서 정함. `wet_season` 철 B4 241회, `fading_fire` 철 실패 원인 미확인.

- 12-24 07:20 [30분 점검] FLAME world에서 사람이 쓴 world knowledge의 smelt가 12번 중 0번 성공(`s13` `fading_fire` 철 5/5 실패, `wet_season` 철 7/7 실패; 횃불과 화로를 각각 명령으로 놓아 실제 지형에서 맞닿지 않음, 실패 1번 약 1000 step). [스스로 정한 것] (1) FLAME을 "여섯 면에 불"에서 "화로 위·옆 칸의 block light 12 이상(횃불 2칸 안)"으로 바꿈(`flame_near()`); `smelter_1224h` 19/19. (2) `hard_rock`, `smelter`의 WEAR(k=8) → WEAR3(k=3): `smelter` 돌 곡괭이가 사람이 쓴 world knowledge로도 14400 step 실패(W1 102), `hard_rock` 철 22703 step. `flint_age`는 WEAR 그대로(돌 6280, 철 11022, 다이아몬드 31776 성공). 네 world(`smelter`, `hard_rock`, `fading_fire`, `wet_season`) 게임 안 확인 `_1224i` 도는 중 → 통과하면 옛 구성 에피소드를 멈추고 새 tag로 검. 도는 것: runner 9, 에피소드 약 18. 끝난 것: `s15` `deep_mine` 돌 곡괭이 성공(화면 닫기 수정 뒤; 고치기 전 14400 step 실패), `flint_age` 다이아몬드 성공 31776/72000, `wet_season` 철 실패 24000(B4 269).

- 12-24 08:15 [30분 점검] [사용자] 보고는 목적과 draft flow에서의 위치를 적고, world 준비 단계 → 본 실험 시작 여부 순으로; world는 rule을 풀어 쓴 말로; "게임 안 확인" 대신 "rule과 명령의 스크립트 시험". 30분 예약을 이 틀로 다시 걺(`0d9f4782`). 한 것: `hard_rock`(WEAR3) 스크립트 시험 21/21 → 옛 구성 행을 멈추고 `s16`으로 검. 같은 제한 시간 비교 `s17`(tag `batch-1224-s17`, 기억 없음, `MM_TIME_SCALE=2`): rule 없는 world(`standard_n6_v2`) 4 task, `prop_slowwear_fuel`·`flint_age` 돌·철. 도는 것: runner 11, 에피소드 약 26. 결과: **rule 없는 world의 기억 없음(고친 명령): 돌 곡괭이 2569, 철 곡괭이 5603 step 성공** → 철 단계의 실패를 rule 탓으로 읽을 수 있게 됨. `s16` 새 FLAME(2칸): `smelter` 사람이 쓴 world knowledge 돌 2646·철 7545 성공(옛 rule에서는 돌 14400 실패), `fading_fire` 돌 2576, `wet_season` 돌 5403 성공; 기억 없음: `smelter` 돌 성공 1870·철 실패(B4 25), `fading_fire` 돌 성공 2121·철 실패(B4 8), `wet_season` 돌 실패 7200(W2 2)·철 실패. 즉 FLAME world는 돌 단계는 안 막고 철 단계(제련)부터 막음.

- 12-24 08:45 [30분 점검] 도는 것: runner 10, 에피소드 약 21, 스크립트 시험 없음. 결과 — rule 없는 world 기억 없음(2배 한도): 돌 2569, 철 5603, **다이아몬드 11247 성공**, 금 도는 중. `smelter`(FLAME 2칸, WEAR3) 사람이 쓴 world knowledge: 돌 2646, 철 7545, **금 주괴 19291 성공**; 기억 없음 돌 성공·철 실패. `hard_rock`(WEAR3): 기억 없음 돌·철 실패(C1 13~15, W1 52~79), 사람이 쓴 world knowledge 돌 성공 8516. 같은 한도(2배) 기억 없음: `prop_slowwear_fuel` 돌 9934 step째·철 11097 step째 아직 돌 단계(C1 19~27, W1 78~82), `flint_age` 13715 step째 나무 단계(subgoal 4). 볼 것: `prop_slowwear_fuel` 금 주괴(사람이 쓴 world knowledge)가 1370턴에 17506 step(턴당 step이 적음), `deep_mine` 철 21577 step째 subgoal 6.

- 12-24 09:25 [30분 점검] **원인 확정: 사람이 쓴 world knowledge의 파 내려가는 절차가 올라올 수 없는 계단을 만들고 있었음.** `s13` `prop_slowwear_fuel` gold_05에서 agent가 통나무가 떨어져 올라가려 했으나 forward+jump가 +1.0, 그다음 +0.2에서 막힘 → 180도 돌기만 130턴. 절차("발 앞 블록과 그 아래 블록")는 계단 한 칸을 2블록 높이로 만들어 점프가 안 됨. 확인 `out3`(tag `batch-1224-out3`, rule 없는 world, 기억 없음): 3블록 높이 계단은 1842 step에 지표로 올라와 성공, 2블록 높이 계단은 2437 step에 y 55 → 63(걸어 못 올라오고 위로 파는 중). 12-24 02:20의 계단 확인(2/2 성공)은 내가 명령으로 만든 4블록 높이 계단이어서 이것을 놓쳤음. 고침(`35ba8b8`): 절차를 "눈높이 블록 → 발 앞 → 그 아래, 3블록 높이"로. [스스로 정한 것] 옛 절차로 돌던 받침 rule world의 사람이 쓴 world knowledge 행(내 `s13` psf, `s15` dm, `s16` hr, `s18` 전부)을 멈추고 tag `batch-1224-s19`로 다시 검: `prop_slowwear_fuel` 4 task + 나무 수량을 적은 변형(금 24개, 다이아몬드 32개)으로 금·다이아몬드 2개, `hard_rock` 4, `deep_mine` 4. [사용자] 나무를 충분히 챙겨야 함을 알면 해결되는지 병렬 확인, 지하에서 못 나온 원인을 분석해 해결까지. 그 밖의 결과: 같은 한도(2배) 기억 없음 — `prop_slowwear_fuel` 돌 14400 실패(C1 35, W1 111), `flint_age` 돌 14400 실패; rule 없는 world 다이아몬드 11247 성공. `hard_rock`(WEAR3) 사람이 쓴 world knowledge 철 13371 성공(옛 절차). `smelter` 금 19291 성공. `deep_mine` 철 24000 실패(옛 절차).

- 12-24 09:45 [30분 점검] 도는 것: runner 7, 에피소드 약 17(`s19` 14 포함), 스크립트 시험 없음. 끝난 것: `out3` 2블록 높이 계단도 결국 성공(4193 step, 위로 파서 올라옴; 3블록 높이는 1842). **`smelter`(화로 2칸 안 불 + 연료 + 화로 위 공간 + 느린 닳기) 사람이 쓴 world knowledge 4/4: 돌 2646, 철 7545, 금 19291, 다이아몬드 32439** → 어려운 task까지 확정된 첫 world(기억 없음: 돌 성공, 철 실패). 같은 한도(2배) 기억 없음 4/4 실패: `prop_slowwear_fuel` 돌 14400·철 24000(C1 53, W1 172), `flint_age` 돌 14400·철 24000. `fading_fire`와 `wet_season`은 사람이 쓴 world knowledge도 철 24000 실패(새 FLAME에서도) → 후보에서 뺄 쪽으로 봄(금·다이아몬드 행만 끝까지 둠). `flint_age` 금은 68133/72000 step째.

- 12-24 10:15 [30분 점검] 도는 것: runner 4, 에피소드 약 12(`s19` 11 + rule 없는 world 금), 스크립트 시험 없음. 끝난 것: `s19`(3블록 높이 절차) 사람이 쓴 world knowledge 돌 3/3 성공 — `prop_slowwear_fuel` 4299, `hard_rock` 3864(옛 절차 8516), `deep_mine` 3963(옛 5804). `flint_age` 금 주괴 72000 실패($13.4, 2828턴; 원인 아직 안 봄). [스스로 정한 것] `fading_fire`, `wet_season`의 남은 금·다이아몬드 행 4개를 멈춤(내 `s16_ff_hw`, `s16_ws_hw`; 결과 폴더 그대로): 사람이 쓴 world knowledge로도 철 24000 실패라 후보에서 뺐고, 44000 step째 subgoal 13~15, 7~10에서 더 쓰는 것은 맞지 않는 설정에 쓰는 비용. 09:45 보고에는 "끝까지 둔다"고 했던 것을 바꿈. `s19`에 남은 것: "no room to put the log/crafting_table down" 15번(좁은 굴에서 놓을 자리).

- 12-24 10:45 [30분 점검] 도는 것: runner 4, 에피소드 11(`s19` 10 + rule 없는 world 금 45322 step째), 스크립트 시험 없음, 죽은 실행 없음. 끝난 것: `hard_rock` 사람이 쓴 world knowledge 철 12249 성공(3블록 높이 절차). `s19` 나머지는 10600~22400 step째. "통나무가 없다" 턴은 에피소드당 0~12(옛 절차의 금 행은 614)로 줄었음. 남은 실패 outcome: 통나무 놓을 자리 없음 13, 작업대 놓을 자리 없음 7.

- 12-24 10:50 **본 실험 첫 단계 시작(기록 기반 방법의 학습).** world `smelter`(사람이 쓴 world knowledge로 돌·철·금·다이아몬드 4/4, 기억 없음은 철 실패), tag `batch-1224-s20`, seed offset 0, 제한 시간 1배, 학습 task: 돌 00,02,04,06,08 + 철 00,02(12-23 `multi_fire`와 같은 고르기; 이 world의 rule은 제련 단계부터 걸려서 숯(`o1_stone_04`)과 철 task가 들어가야 rule을 만남). Optimus-1 메모리 store `o1m_s20r_sm`(port 26000), MineEvolve store `me_s20me_sm`(port 26400), `experiments/phase1.py --plan --levels stone,iron`. 로그 `batches/1224-s20/run_data/logs/learn_sm_{o1m,me}.log`. [스스로 정한 것] 추정 약 $20~30.

- 12-24 11:15 [30분 점검] 도는 것: runner 4 + 학습 2, 에피소드 약 15, 스크립트 시험 없음, 죽은 실행 없음. `s20` 학습(`smelter`): MineEvolve 돌 레벨 5개 중 4 성공(00, 02, 06, 08: 1640~2108 step), 숯(`o1_stone_04`)은 7200 실패 → rule을 만남; 철 레벨 시작. Optimus-1 메모리 돌 00, 02, 06 성공, 04와 08 도는 중. `s19`: 끝난 것 없음(16000~30000 step째). rule 없는 world 금 52908 step째 subgoal 10.

- 12-24 11:55 **지하에서 못 나오는 것은 rule과 무관한 agent 쪽 문제로 확인, 명령 `up`을 추가.** rule 없는 world의 기억 없음 금 주괴(`s17`, 2배 한도)도 같은 모양이었음: y 33에서 나무가 떨어진 뒤 19500 step째부터 52900 step째까지 "지표로 가야 한다"고 적으며 위·옆·아래를 번갈아 보기만 함(keys 619턴). 즉 방법을 알고(자갈 58개로 쌓아 올라간다고 적음) 실행을 한 턴에 한 동작씩 하다가 매 턴 다시 살펴보는 데로 돌아감. 고침(`3351c40`): 명령 `{"type":"up","n":k}` — 한 층마다 발밑에 블록을 놓고, 머리가 막히면 위 블록을 곡괭이로 캠(최대 16층). 스크립트 시험 3/3(닫힌 방에서 돌 4칸 뚫고 6층, 맨땅 3층, 곡괭이 없이 5층; `worlds_check/up_probe_b`; 첫 실행은 시뮬레이터 시작 timeout). 사람이 쓴 world knowledge의 "나무가 떨어지면" 문장에 up 명령을 적음. [스스로 정한 것] 명령 목록이 바뀌었으므로 `s20` 학습(약 $3 사용)과 `s17` 금 행을 멈추고 tag `batch-1224-s21`로 다시 검: `smelter` 학습 2개(store `o1m_s21r_sm`, `me_s21me_sm`), rule 없는 world에서 막힌 방·2블록 계단 나오기와 금 주괴(2배). `s19`(받침 rule world 10개)는 옛 명령 목록으로 계속 둠(world 확인용, 표 수치 아님).

- 12-24 12:20 [30분 점검] **agent가 `up` 명령을 골라 씀**(`s21`, rule 없는 world, 기억 없음): 막힌 방 10턴 2397 step $0.04(이전 1897~2332 step), 2블록 높이 계단 12턴 2144 step(이전 4193). `s19`(옛 명령 목록)에서 같은 증상이 또 나옴: `hard_rock` 다이아몬드가 19383 step에 "통나무가 없다"며 제자리에서 60턴 → 새로 넣은 종료 장치(no_progress)로 끝남. `prop_slowwear_fuel` 철은 20326 성공($4.75). [스스로 정한 것] `s19`의 남은 9개를 멈추고(결과 폴더 그대로) `up` 명령이 든 tag `batch-1224-s22`로 다시 검: `prop_slowwear_fuel` 철·금·다이아몬드 + 나무 수량 변형 금·다이아몬드, `hard_rock` 금·다이아몬드, `deep_mine` 철·금·다이아몬드(2배 한도). `s21` 학습(`smelter`): Optimus-1 메모리 돌 02, 06 성공, MineEvolve 돌 단계 도는 중. rule 없는 world 금(2배) 4692 step째 subgoal 7.

- 12-24 12:45 [30분 점검] 도는 것: runner 4 + 학습 2, 에피소드 약 15, 스크립트 시험 없음, 죽은 실행 없음. 끝난 것: 학습(`s21`, `smelter`) 돌 00, 02, 06을 두 방법 모두 성공(1885~6903 step); 숯(04)과 횃불(08)은 도는 중. `s22`(받침 rule world, `up` 명령) 10개는 4000~7400 step째; agent가 `up`을 4번 씀(3번 성공, 1번 "위 블록이 안 깨짐"). rule 없는 world 금(2배) 14586 step째 subgoal 8.

- 12-24 13:15 [30분 점검] 도는 것: runner 3 + 학습 3, 에피소드 약 15, 죽은 실행 없음. **rule 없는 world 기억 없음(2배) 금 주괴 17637 성공($1.55)** → 기준선이 돌 2569, 철 5603, 금 17637, 다이아몬드 11247로 4/4(금은 `up` 명령이 든 `s21`, 나머지는 `s17`). 학습(`s21`, `smelter`) 돌 단계 끝: Optimus-1 메모리 3/5(숯 04와 횃불 08 실패, $2.94), MineEvolve 4/5(숯 실패, $3.51); 철 단계 시작. `s22` 10개는 9000~14000 step째, `up` 9번 중 7번 성공(실패: 위 블록 안 깨짐 1, 놓을 블록 없음 1). [스스로 정한 것] 우리 방법 학습의 시험 한 건을 검: `smelter`, 숯 task(`o1_stone_04`), store `wk_s21wk_sm`, 설정 `hyperparams_q24.yaml`, port 27200, 로그 `batches/1224-s21/run_data/logs/learn_sm_ours.log`(약 $5~10).

- 12-24 13:25 [30분 점검] **기록 기반 방법의 학습이 끝남**(`s21`, `smelter`, seed offset 0, 7 task): Optimus-1 메모리 돌 3/5 + 철 0/2($5.41), MineEvolve 돌 4/5 + 철 0/2($6.69). 숯과 철 task에서 모두 실패 = 학습 중 rule을 만났고 넘지 못함. **첫 test를 검**(같은 tag, seed offset 1, 학습에 안 쓴 task `o1_iron_01`, `o1_gold_05`, `o1_diamond_05`, 제한 시간 1배, 4행 x 3 task = 12 에피소드, 주문 `t1_sm_{nm,o1m,me,hw}_*_s1`): 기억 없음 / Optimus-1 메모리(고정) / MineEvolve(고정) / 사람이 쓴 world knowledge. 추정 약 $30. 우리 방법 학습 시험(숯 task)은 메모리 없는 에피소드가 도는 중. `s22` 10개는 12500~20800 step째, 끝난 것 없음.

- 12-24 13:45 [30분 점검] 도는 것: runner 7 + 학습 1, 에피소드 약 20, 죽은 실행 없음. 첫 test(`t1`, `smelter`, seed offset 1, 1배 한도): 철 곡괭이 — 사람이 쓴 world knowledge 5380 성공, **Optimus-1 메모리(고정) 9984 성공**(B4 16, F3 9번 걸린 뒤), 기억 없음 7678 step째, MineEvolve 9987 step째; 금·다이아몬드 8행은 7800~11900 step째. `s22`(받침 rule world, `up` 명령, 2배 한도): `deep_mine` 철 23573 성공(한도 24000 직전), `prop_slowwear_fuel` 철 24002 실패(`s19`에서는 20326 성공) → 이 world의 철은 2배 한도에서도 경계선. 우리 방법 학습 시험: 메모리 없는 숯 에피소드 7200 실패($1.38) → loop 시작(13:27).

- 12-24 14:20 [30분 점검] **정정: 학습의 숯 task(`o1_stone_04`, seed offset 0) 실패는 rule 때문이 아니었음.** 세 방법 모두 7200 step 동안 통나무를 하나도 못 얻음(끝 인벤토리: 흙, 모래). 시작 지점이 모래 해안이고 근처에 나무가 없음. 12:45와 13:25에 "숯에서 rule을 만났다"고 적은 것은 틀림. rule을 만난 것은 철 task: 두 방법 모두 화로와 철광석(또는 석탄)을 들고 12000에서 끝남. 우리 방법 학습 시험도 이 숯 task라서 loop가 "통나무 얻기"에 실험 2번(둘 다 Refuted 0/3)을 씀 → [스스로 정한 것] 멈추고(약 $3) `o1_iron_00`으로 다시 검(store `wk_s21wk2_sm`, port 27600, 로그 `learn_sm_ours2.log`). 첫 test(`t1`, `smelter`, seed offset 1, 1배) 철 곡괭이 4행: 사람이 쓴 world knowledge 5380 성공, Optimus-1 메모리 9984 성공, MineEvolve 12000 실패(B4 38), 기억 없음 12000 실패(B4 0, 화로 단계에 못 감). 다이아몬드: 사람이 쓴 world knowledge 10998 성공, 나머지 15000~18000 step째(B4 27~59). `s22`: 새로 끝난 것 없음(21000~34500 step째).

- 12-24 14:45 [30분 점검] 도는 것: runner 7 + 학습 1, 에피소드 약 16, 죽은 실행 없음. 지난 30분에 끝난 것 없음. 첫 test(`t1`, `smelter`) 금·다이아몬드: 기억 없음 다이아몬드 21438 step째(B4 89), MineEvolve 21792(B4 37), Optimus-1 메모리 25778(B4 109) — 세 행 모두 화로 rule에 계속 걸리는 중; 사람이 쓴 world knowledge 금 27876 step째 subgoal 13. `s22` 받침 rule world 8개는 24400~41300 step째(한도 72000). 우리 방법 학습 시험(`o1_iron_00`)은 메모리 없는 에피소드 도는 중.

- 12-24 15:15 [30분 점검] 도는 것: runner 7 + 학습 1, 에피소드 약 18, 죽은 실행 없음. 끝난 것: 우리 방법 학습 시험의 메모리 없는 `o1_iron_00` 12000 실패($1.51) → loop 시작(15:03). 첫 test(`t1`, `smelter`, 1배 한도 36000): 다이아몬드 — 기억 없음 27227(B4 130), Optimus-1 메모리 29621(B4 137), MineEvolve 29951(B4 47, subgoal 11); 금 — 사람이 쓴 world knowledge 35184 step째 subgoal 13(한도 직전; seed offset 0에서는 19291 성공), Optimus-1 메모리 26782 subgoal 12, MineEvolve 30459, 기억 없음 20812. `s22` 받침 rule world 8개는 28800~48200 step째; 사람이 쓴 world knowledge를 받고도 rule에 계속 걸림(`prop_slowwear_fuel` 다이아몬드 W1 191, 나무 수량 변형 C1 110).

- 12-24 15:45 [30분 점검] 도는 것: runner 5 + 학습 1, 에피소드 약 12, 죽은 실행 없음. 첫 test(`t1`, `smelter`, seed offset 1, 한도 36000) 끝난 것: MineEvolve 다이아몬드 36000 실패(B4 47, $5.10), MineEvolve 금 36000 실패($5.20), **사람이 쓴 world knowledge 금 36000 실패**($4.81; 철 곡괭이까지 만들고 y 12에서 굴을 팠으나 금 광석을 못 찾음, "화로 놓을 자리 없음" 10번, "작업대 놓을 자리 없음" 7번) → 금 주괴는 rule을 알아도 seed에 따라 갈림(offset 0은 19291 성공). 남은 4개: 기억 없음 다이아몬드 32723(B4 172)·금 25363, Optimus-1 메모리 다이아몬드 35493(B4 169)·금 32035. 우리 방법 학습 시험(`o1_iron_00`): 첫 실험 "화로·석탄·철광석이 있으면 smelt iron_ingot이 된다" → Refuted 0/2(맞는 판정: 불이 없으면 안 됨). `s22` 받침 rule world 8개는 32900~51000 step째.

- 12-24 16:20 [30분 점검] **첫 test에서 주장과 어긋나는 결과.** `t1`(`smelter`, seed offset 1, 한도 36000) 11/12 끝남: 다이아몬드 — 사람이 쓴 world knowledge만 성공(10998), 기억 없음(B4 198)·Optimus-1 메모리(B4 170)·MineEvolve 36000 실패. 금 주괴 — **Optimus-1 메모리 33189 성공**, 사람이 쓴 world knowledge·MineEvolve 실패, 기억 없음 31213 step째. 철 곡괭이 — 사람이 쓴 world knowledge, Optimus-1 메모리 성공; 기억 없음, MineEvolve 실패. Optimus-1 메모리가 화로 rule을 넘은 두 번을 턴 기록에서 봄: rule을 알아낸 것이 아니라 **우연히 충족**(철: "용암 옆 벽에서 실패했으니 돌아서 다시" → 성공; 금: "좁아서 실패한 듯, 트인 곳에서 다시" → 성공. 용암과 이미 놓인 횃불이 화로 2칸 안의 빛 12 이상을 만듦). 즉 "화로 2칸 안에 불" rule은 지하에서 다른 이유로 생긴 빛으로 우연히 넘어감(12-23 `rain_furnace`를 뺀 이유와 같은 종류). [스스로 정한 것] 우연히 넘는 비율을 싸게 재려고 철 곡괭이만 seed offset 2, 3, 4로 기억 없음과 Optimus-1 메모리 6개를 검(`t1b_sm_iron`, 약 $8). 우리 방법 학습 시험: 실험 1개 Refuted 0/2 뒤 진행 중. `s22` 받침 rule world 8개 36000~57000 step째.

- 12-24 16:45 [30분 점검] 도는 것: runner 4, 에피소드 약 13, 죽은 실행 없음. `t1`(`smelter`, seed offset 1) 12/12 끝: 기억 없음 금 36000 실패($7.27). `t1b`(철 곡괭이, seed offset 2~4): 기억 없음 s3 12002 실패(B4 23), 나머지 5개 7200~9700 step째. **우리 방법 학습 시험이 끝남(`o1_iron_00`, store `wk_s21wk2_sm`, 13 에피소드, 48012 step, $7.67): world knowledge 2개, 둘 다 Refuted** — "화로·석탄·철광석이 있으면 smelt가 된다" 0/2, "연료가 판자이고 앞뒤 땅이 비어 있으면 된다" 0/3. Supported 없음: 불이 필요하다는 조건을 찾지 못하고 끝남. `s22` 받침 rule world 8개 42000~63000 step째(한도 72000), 사람이 쓴 world knowledge를 받고도 C1·W1에 수십~200번 걸림.

- 12-24 17:15 [30분 점검] 도는 것: runner 3, 에피소드 7(`s22`), 죽은 실행 없음. **우연 충족 비율(`t1b`, `smelter`, 철 곡괭이, seed offset 2~4): 6/6 실패**(기억 없음 3, Optimus-1 메모리 3; B4 18~32번 걸리고 못 넘음). 합치면 철 곡괭이 — 기억 없음 0/4, Optimus-1 메모리 1/4, MineEvolve 0/1, 사람이 쓴 world knowledge 1/1. 우연히 넘는 일은 있으나 드묾 → `smelter`는 유지, 다만 표에는 seed를 늘려 비율로 적어야 함. 우리 방법 학습 시험의 가설 4개를 읽음(`results/ours_loop/p1-s21wk2_sm-o1_iron_00-s0/*/e*_experiment.json`): 전부 "석탄을 더 캐고 / 평평한 곳으로 올라가 / 화로를 직접 놓고 / 밀 씨앗을 옆에 놓고 smelt" — 놓는 자리와 연료만 바꿈, 빛이나 불은 한 번도 안 나옴. 이 world에서는 제련이 성공한 장면이 한 번도 없어서 성공과 실패를 견줄 자료가 없음. `s22` 받침 rule world 7개 46000~70000 step째(한도 72000).

- 12-24 17:45 [30분 점검] 도는 것: runner 3 + 학습 1, 에피소드 6, 죽은 실행 없음. `s22`(받침 rule world, 사람이 쓴 world knowledge, `up` 명령, 2배 한도 72000): **`prop_slowwear_fuel` 금 72000 실패($13.47, C1 110, W1 77), `deep_mine` 다이아몬드 72000 실패($11.52)**; 남은 5개는 52900~67800 step째로 한도에 가까움. 받침 rule world는 rule을 받고도 금·다이아몬드를 못 풂 → "rule을 알면 푼다"를 만족하지 못함. [스스로 정한 것] 우리 방법 학습 시험을 `flint_age`에서 한 건 검(tag `batch-1224-s23`, `o1_stone_00`, store `wk_s23wk_fa`, 설정 `hyperparams_q24.yaml`, port 27200, 로그 `batches/1224-s23/run_data/logs/learn_fa_ours.log`, 약 $8): 성공과 실패가 저절로 갈리는 rule(도구 없이 나무가 안 캐짐, 곡괭이 닳음)에서는 조건을 찾는지 봄.

- 12-24 18:15 [30분 점검] 도는 것: runner 2 + 학습 1, 에피소드 약 5, 죽은 실행 없음. `s22`: `deep_mine` 금 72000 실패($13.93) → 받침 rule world의 금·다이아몬드 끝난 3개가 전부 한도 실패; 남은 4개 57300~67800 step째. 우리 방법 학습 시험(`flint_age`, `o1_stone_00`): 메모리 없는 에피소드 7200 실패($0.69) → loop 시작(18:13).

- 12-24 18:45 [30분 점검] 도는 것: runner 2 + 학습 1, 에피소드 약 6, 죽은 실행 없음. `s22`: `hard_rock` 금 70818 step에 끝(no_progress, $16.23; W1 176, C1 82) → 받침 rule world의 금·다이아몬드 끝난 4개 전부 실패; 남은 3개 60500~70800 step째. 우리 방법 학습 시험(`flint_age`, `o1_stone_00`): 실패 지점이 "flint 3개 얻기"로 잡혔고 실험 2개가 "자갈을 캔다 / 물가로 가서 자갈을 캔다"(판정 전). 메모리 없는 에피소드는 판자 4, 막대 7, 작업대를 들고 나무 곡괭이를 만들려다 끝남. 확인할 것: craft 명령의 실패 문구가 바뀐 레시피("missing material: flint")를 그대로 알려 주는지 — 그러면 이 world의 rule 일부는 숨은 것이 아니라 첫 실패에서 읽힘.

- 12-24 19:15 [30분 점검] 도는 것: runner 2 + 학습 1, 에피소드 약 4, 죽은 실행 없음. `s22`: `prop_slowwear_fuel` 다이아몬드 72000 실패($16.42, W1 233) → 받침 rule world의 금·다이아몬드 끝난 5개 전부 실패; 남은 3개(`hard_rock` 다이아몬드, 나무 수량 변형 2개) 64700~68600 step째. 우리 방법 학습 시험(`flint_age`): 실험 3개째, world knowledge 1개 Refuted 0/2("물가 자갈에서 steve 'dig gravel' → flint"). rule별 거르기(기록 기준, 실행 없음): 실패 문구로 드러남 = 바뀐 레시피(A2~A5); 우연히 넘음 = 화로 위 공간(F3: 다른 곳에서 다시 하면 넘음, Optimus-1 메모리 49번 걸린 뒤 통과), 석탄 연료(F2: 원래 석탄을 쓰는 일이 많음), 화로 근처 불(B4: 드묾, 철 1/4); rule을 알아도 어려운 task 실패 = 받침(C1), 횃불 꺼짐·어둠(B2, B7; 철에서 실패); 세 기준을 넘는 것 = 곡괭이 닳음(W1), 도구 없이 나무 안 캐짐(A1), 화로 근처 불(B4, 비율로 적을 때).

- 12-24 19:45 [30분 점검] 에피소드는 모두 끝남(runner 0). **[사용자 질문의 답] 나무를 충분히 챙겨야 함을 알면 해결됨(한 seed, 한도 직전):** `s22` `prop_slowwear_fuel`, 2배 한도 72000 — 나무 수량을 적은 사람이 쓴 world knowledge는 금 주괴 71959 성공($17.80), 다이아몬드 67774 성공($19.08); 수량이 "12개 이상"뿐인 쪽은 금 72000 실패($13.47), 다이아몬드 72000 실패($16.42). `hard_rock` 다이아몬드 72000 실패($17.51; 수량 문장 없음). 즉 받침 rule은 "알면 푼다"가 성립하나 약 7만 step과 $18이 듦 → 19:15의 "받침 rule은 어려운 task에 못 씀"을 고침: 쓸 수 있으나 비쌈. 우리 방법 학습 시험(`flint_age`, `o1_stone_00`) 끝: 13 에피소드, 41070 step, $6.87, Supported 없음. [스스로 정한 것] 세 기준을 넘은 rule로 world `tool_wear_flame`(FLINT + WEAR3 + FLAME, 20 checks)를 만들고 스크립트 시험을 검(`worlds_check/tool_wear_flame_1224k`).

- 12-24 20:15 [30분 점검] 도는 것: 스크립트 시험 1개, 에피소드 없음. `tool_wear_flame` 스크립트 시험 19/20(`_1224k`): "불 없이 제련하면 아무것도 안 나옴"이 실패(숯 1개가 나옴). 같은 확인이 `smelter`에서는 통과했음. 의심: 이 world는 부품 순서가 FLINT, WEAR3, FLAME이라 앞 확인(닳은 곡괭이로 smelt, 횃불을 줌)이 놓은 횃불이 그 자리에 남음 → 확인의 순서 문제인지 rule 문제인지 가리려고 부품 순서를 FLAME, FLINT, WEAR3로 바꿔 다시 검(`_1224l`). 통과 전에는 에피소드를 걸지 않음.

- 12-24 20:45 [30분 점검] 도는 것: 스크립트 시험 1개, 에피소드 없음. `tool_wear_flame` 순서를 바꾼 시험(`_1224l`)도 19/20: 이번에는 "불 없이 제련" 확인은 통과하고, FLINT의 "시작 지점 옆에 자갈이 있다" 확인이 실패(다른 확인이 agent를 옮긴 뒤라서). 두 실행을 합치면 20개 확인이 모두 한 번씩 통과 → rule은 맞고 확인의 순서 의존이 문제. 고침: 제련 확인이 시작 전에 주변에 남은 횃불을 치움(`scripts/check_world.py`), 부품 순서는 FLINT, WEAR3, FLAME으로 되돌림. 다시 검(`_1224m`).

- 12-24 20:58 [사용자] "우리 방법론 개선으로 가야할 것 같음 왜 못찾았을까". 기록에서 찾은 원인 넷(`batches/1224-s21/results/ours_loop/p1-s21wk2_sm-o1_iron_00-s0/*/system2.jsonl`): (1) 버그 — `designer/contrast.py` `differences`의 반복 변수 `kind`가 인자 `kind`를 덮어써 `KINDS["SHORT"]` KeyError, 성공 턴과 실패 턴의 프레임 비교가 매번 오류(옛 기록에서 `contrast` 2건, `contrast_llm_error` 17건). 고침(`a39a008`). (2) 내 설정 실수 — `hyperparams_q24.yaml`에는 `changeable`(성공 사례가 없을 때 바꿔 볼 것을 뽑는 단계), `object_turns`, `setup_check`, `object_frames`가 없음(`q22d`에 있음). (3) 실험이 가설을 시험하지 못함 — occurrence 판정 40건 중 행동이 일어난 것 5건. (4) 명령의 실패 문구가 가설을 끎 — 첫 에피소드 smelt 실패 12번 중 4번이 "화로 놓을 자리 없음", 가설 4개 중 2개가 자리. 조치: 설정 `hyperparams_q25.yaml`(q22d + 실험 9번, 실패 지점당 4번), tag `batch-1224-s24`, `smelter` `o1_iron_00`, store `wk_s24wk_sm`, 저장 간격 200, port 27200, 로그 `batches/1224-s24/run_data/logs/learn_sm_ours3.log`(20:58 시작, 약 $8). `tool_wear_flame` 스크립트 시험 `_1224m` 도는 중.

- 12-24 21:05 [사용자] (1) "우연히라도 풀려야 기록을 보고 파악 가능하지 않나" → "우연히 넘어가지 않음"을 world 기준에서 뺌(우연한 성공은 배울 자료; 측정 때는 비율로 적음). 확정된 world 2개: `smelter`, `flint_age`. (2) 어두우면 돌과 광석이 안 나오는 rule(B1, 12-21 `dark_stone`)을 되살림: "살려도 될꺼 같은데 … 어두우면 안보이잖아 <이거에서 온걸꺼야". 12-23에 "출처 없음"으로 꺼 둔 것이었음. 부품 `DIM`으로 넣고 world `dark_wear`(DIM + WEAR3 + FUEL, 21 checks)를 만듦; 화로 근처 불(FLAME)과는 함께 넣지 않음(횃불 ← 숯 ← 화로 ← 횃불로 맞물림). 스크립트 시험 `_1224n` 시작. (3) 사용자 확인: night vision과 낮 고정은 꺼져 있음 — 설정 `night_vision: false`, `daylight_cycle: true`, 게임 안 값도 `smelter_1224i`의 game 확인에서 `doDaylightCycle: true`, `night_vision: false`로 읽힘. `tool_wear_flame` 스크립트 시험 20/20(`_1224m`).

- 12-24 21:10 [사용자] (1) "꼭 모드가 실제 있어야할 필요는 없고 우리가 조합한 월드라고 괜찮음 ~~를 참고했다라고 말할 수 있으면 문제 없음". (2) "저 월드들에서 우리 방법론 개선 + 디버깅을 해야할듯" → 다음 일은 우리 방법의 개선과 디버깅. (3) "룰이 하나만 있는 월드는 우리 목표가 아니라는점 … 목표 생각할 때 항상 draft를 검토" → draft `04_experiments.tex`를 다시 읽음: 주 표는 여러 rule이 함께 다른 environment 3칸(원시 시작, 불, 갱도) + rule 하나짜리 비교 2칸; 행에 WALL-E 2.0이 있음; task마다 seed 3개; online 방식 그림. 지금 world의 대응: 원시 시작 = `flint_age`, 불 = `smelter`, 갱도 = `dark_wear`(스크립트 시험 중). (위 두 줄의 시각을 21:00, 21:40으로 잘못 적었던 것을 20:58, 21:05로 고침.) 방법 디버깅에서 더 찾은 것(`s21` 학습 시험의 rollout): rollout에서는 smelt가 실제로 실행되고 "nothing came out"으로 실패했는데 occurrence 판정은 대부분 None → 판정이 유효한 시도를 버림; smelt가 `RuntimeError('Timeout!')`로 끝난 것 2번.

- 12-24 21:12 [사용자] "갱도 월드 같은건 너무 비싸다면 오래 걸리는 이유가 있는 부분을 단축 시키면 안되나? 예를 들어 너무 오래 걸리는 재료의 드랍을 n배 한다던가". 받침 rule world의 7만 step이 어디에 쓰였는지 셈(`s22` 두 에피소드, 턴 기록): 캐기(keys attack) 42~45%(약 1000턴, 한 턴에 한 블록), craft 14~23%, 받침 놓기 5~7%(117번 x 44 step), equip 4~5%(187번 x 20 step), smelt 2~7%, 나무 베기(steve) 2~7%. 다이아몬드 에피소드에서는 **"craft stick"이 판자 없이 29번 실패, 한 번에 361 step = 10469 step(15%)을 아무것도 못 얻고 씀.** 고침: craft가 게임 step을 쓰기 전에 레시피 파일과 인벤토리로 재료를 먼저 확인하고 바로 "missing material"을 돌려줌(`craft_helpers.missing_for_craft`). 재료 드랍 배수는 사용자 허락됨: 어느 재료가 느린지 재서 적용.

- 12-24 21:20 [사용자] "합리적인 것을 선택하고 마저 진행좀 아직도 우리 방법론 개선을 시작 못한게 좀 아쉽네"; "스티브는 그냥 선택지 중하나임"; "n칸 파기" 명령은 draft 검토 뒤 하지 않기로(step의 예가 "mining a stone", 한 명령 안에서 조건이 바뀌면 결과가 섞임). [스스로 정한 것] **STEVE-1 명령을 game 블록이 있는 world에서 뺌**(`MM_NO_STEVE=1`을 episode와 loop가 스스로 켬, `MM_STEVE=1`로 되돌림): 한 번에 여러 블록을 캐 결과가 섞이고, `flint_age` 학습 시험에서 "steve 'dig gravel' → flint"가 Refuted 0/2로 판정됨(맞는 가설인데 STEVE-1의 실패와 구분 못 함). 방법 디버깅에서 찾은 다섯째 원인: **Designer에게 옛 명령 목록이 보였음**(`MM_TOOLS`는 episode 프로세스 안에서만 켜짐; loop 프로세스의 Designer는 place, smelt의 fuel, up이 없는 목록을 봄 → "횃불을 놓고 제련"을 적을 수 없었음). 고침(`9b37a26`). smelt의 `Timeout!` 2번은 버그가 아니라 실험 window(3000 step)가 제련 도중 끝난 것. tag `batch-1224-s26`: 우리 방법 학습 시험 `smelter` `o1_iron_00`(store `wk_s26wk_sm`, 설정 `hyperparams_q25.yaml`, window 6000, 21:16 시작) + STEVE-1 없는 기준선(rule 없는 world, 기억 없음, 2배: 철, 다이아몬드). `s24`, `s25` 학습 시험은 고치기 전 설정이라 첫 에피소드 도중 멈춤(각 약 $1 이하).

- 12-24 21:20 [30분 점검] 도는 것: 스크립트 시험 1(`dark_wear`, 21:05 시작), 에피소드 3(`s26`: 우리 방법 학습 시험의 첫 에피소드, STEVE-1 없는 기준선 2). 끝난 것 없음(건 지 4분). [사용자] 실패 지점을 찾은 뒤 agent가 본 화면을 Designer에게 전부 넣어 줄 수 있는지, 비용이 되는 선에서. 지금 상태(코드 확인): 화면은 세 단계에만 들어감 — observe(턴마다 시작·끝 프레임 → "나타난 것/사라진 것" 글), contrast(얻은 턴과 못 얻은 턴의 프레임), changeable(못 얻은 턴의 프레임). 가설을 쓰는 propose와 check는 글만 봄. 비용(`s21` 학습 시험의 calls.jsonl): 이미지 1장 약 1000 token, 입력 약 $1/100만 token; Designer 전체 $1.42 / 시도 전체 $7.67(나머지는 rollout). 실패 구간의 프레임 전부(58턴 x 2장)를 propose에 넣으면 호출당 약 $0.12, 시도당 약 $1 추가 → 가능한 비용.

- 12-24 21:24 [사용자] "난 근데 넣는게 무조건 맞다고 봄 얼마나 넣을지가 문제지"; "로보틱스나 에이전트로 생각하면 관측인거잖아 화면이 굉장히 중요하지". 구현: 가설을 쓰는 단계(propose)에 실패 구간의 화면을 직접 넣음(`loop.propose_frames: 24`, `hyperparams_q25.yaml`; 실패한 작업의 턴은 시작·끝 두 장, 나머지는 구간에 고르게 시작 한 장; `Loop.propose_frames`, `hypothesis.FRAMES`). 실행 없는 시험(`s21` 실패 시도의 기록으로 propose 2번, 34장): 동작함. 가설 2개는 여전히 자리 쪽("앞뒤로 단단한 바닥", "지상 평지에서 풀을 치우고") — 실패 문구 "no room to put the furnace down"이 끌고 감. 화면만으로는 안 고쳐지고 그 명령 실패를 없애야 함. tag `batch-1224-s27`: 화면을 넣은 학습 시험(`smelter` `o1_iron_00`, store `wk_s27wk_sm`)을 `s26`(화면 없음)과 나란히 돌림.

- 12-24 21:45 [30분 점검] 스크립트 시험 2개 끝남: `dark_wear`(어두우면 돌·광석이 안 나옴 + 곡괭이 닳음 + 석탄 제련) **21/21** (`worlds_check/dark_wear_1224n`); 놓기 수정(땅이 없으면 앞 블록을 파고 놓음, 사방이 막힌 칸에서 craft 포함) **11/11** (`worlds_check/room_probe_a`, 시험용 설정은 scratchpad로 옮김). 에피소드: STEVE-1 없는 기준선(rule 없는 world, 기억 없음, 2배) 철 OK 7295 step($0.66; STEVE-1 있을 때 5603), 다이아몬드 도는 중(8499 step). 우리 방법 학습 시험 2개(`s26` 화면 없음, `s27` 화면 넣음)는 첫 에피소드 도는 중(GPU 4~7이 모두 사용률 97~99%라 느림). 새로 건 것: tag `batch-1224-s28`, `dark_wear`에서 기억 없음과 사람이 쓴 world knowledge, 돌·철·다이아몬드 task 각 1개, 2배(world 확정용).

- 12-24 22:15 [30분 점검] 끝난 것: STEVE-1 없는 기준선(rule 없는 world, 기억 없음, 2배) 철 OK 7295, **다이아몬드 OK 12148 step($2.03; STEVE-1 있을 때 11247)** → STEVE-1 없이 다이아몬드까지 풀림, 빼는 것으로 확정. `dark_wear` 사람이 쓴 world knowledge 돌 OK 1979; 나머지 5개 도는 중(기억 없음 행에서 어두움 rule 8~15번, 닳음 24~25번 걸림). 우리 방법 학습 시험 2개는 **둘 다 rule에 닿기 전에 첫 에피소드가 시간(1배, 12000 step)으로 끝남**: `s26`은 철광석을 못 찾음(loop: "not a failure to learn from", $2.38), `s27`은 "no room to put the crafting_table down" 9번(21:45에 고친 결함, 이 batch는 고치기 전 코드) → `s27`의 loop는 멈춤(결함이 만든 실패에서 배우게 되므로). 고침: 학습도 시험과 같은 2배 시간으로. tag `batch-1224-s28`의 코드(놓기 수정 포함)로 학습 시험 2개를 다시 검(`smelter`, `o1_iron_00`, seed offset 0과 1, 화면 넣음, store `wk_s29a_sm`, `wk_s29b_sm`).

- 12-24 22:52 [30분 점검] `dark_wear`: 사람이 쓴 world knowledge 돌 OK 1979, **철 OK 12638**(어두움 rule 28번, 닳음 23번 걸리고도 풂); 기억 없음 돌·철은 8779~10724 step째 미완(돌 곡괭이 단계, 어두움 9~24번, 닳음 68~73번); 다이아몬드 2개 도는 중. 우리 방법 학습 시험(2배, 화면 넣음, 놓기 수정): `s29a`(seed 0)의 첫 에피소드가 rule에 닿음("nothing came out of the furnace" 5번), `s29b`(seed 1)도 1번. 새 결함 찾음: 놓기 수정의 "파고 놓기"가 smelt 명령에서 `AttributeError: 'SmeltHelper' has no attribute 'find_empty_box'`(s29a 1번; 곡괭이가 hotbar 밖일 때) → 고침(`equip_nodrop`이 빈 칸을 직접 셈), 스크립트 시험 추가(막힌 칸에서 smelt, hotbar 9칸 채움) 2/2 (`worlds_check/room_probe_b`). `s29a/b`는 고치기 전 코드지만 멈추지 않음: 측정이 아니라 loop의 동작을 읽으려는 디버깅 실행이고, 이 오류는 기록에서 가려낼 수 있음.

- 12-24 23:15 [30분 점검] `dark_wear`: 기억 없음 돌 **FAIL 14400**($2.95; 어두움 10번, 닳음 107번), 기억 없음 철 13569 step째 돌 곡괭이 단계(어두움 29, 닳음 115), 다이아몬드 2개 도는 중. 사람이 쓴 world knowledge는 돌·철 OK(앞 줄). 우리 방법 학습 시험 `s29a/b`: 첫 에피소드가 아직 돎(2배 = 24000 step; `s29a` 18311 step, "nothing came out of the furnace" 12번; `s29b` 15640 step, 2번). 느린 까닭: GPU 4~7 사용률 97~99%(다른 사용자와 겹침), 그리고 안 나오는 제련 한 번이 약 1000 step을 기다림. 새 문제 없음.

- 12-24 23:45 [30분 점검] 우리 방법 학습 시험 `s29a`: 첫 에피소드 끝(24000 step, 실패, $2.84), **loop 시작 23:37**. `s29b`는 첫 에피소드 도는 중. `dark_wear`: 기억 없음 철 18351 step째 여전히 돌 곡괭이 단계(어두움 35, 닳음 160); 기억 없음 다이아몬드 11927 step째(어두움 47, 닳음 56, 석탄 제련 9); 사람이 쓴 world knowledge 다이아몬드 7900 step째. 새 문제 없음.

- 12-25 00:17 [30분 점검] 우리 방법 학습 시험 `s29a`의 첫 가설을 기록으로 읽음. **(가) 화면에서 "바꿔 볼 것"을 뽑는 단계가 처음으로 제대로 돌았고 rule의 조건이 후보에 들어 있음**: 6개 중 "화로 옆에 횃불이 없다 → 옆에 횃불을 놓는다"(5번째), "화로 위가 열려 있다"(3번째). agent가 횃불도 갖고 있었음. 가설 단계에 화면 34장이 들어간 것도 확인. **(나) 문제 둘**: ① 실패한 작업의 대상을 "gray stone block with tan spots"(철광석)로 잡음 — 대상을 캐기 턴의 화면에서만 읽기 때문. 그래서 첫 가설이 "손을 비우고 그 돌 블록을 보며 smelt"라는 뜻 없는 것이 됨. ② 후보를 순서대로 하나씩 시험하는데 한 실패 지점에 4번까지만 허용 → 횃불(5번째)에 닿기 전에 끝남. 고침: smelt/craft 명령이 실패한 작업이면 대상을 "그 명령이 놓는 화로/작업대"로 둠(`ours_loop.py`); `hyperparams_q25.yaml` tries_per_failure_point 4→10, max_experiments 9→14. tag `batch-1225-s30`: `s29a`의 첫 에피소드에서 loop만 다시 돌림(store `wk_s30a_sm`; 80분짜리 첫 에피소드를 다시 하지 않음). `s29a/b`의 loop는 판정 단계를 읽으려고 그대로 둠. `dark_wear`: 기억 없음 철 23316 step째 돌 곡괭이 단계; 다이아몬드 2개 도는 중(기억 없음 15400, 사람이 쓴 world knowledge 14610).

- 12-25 00:50 [30분 점검] `dark_wear`: 기억 없음 철 **FAIL 24000**($5.60; 어두움 43번, 닳음 212번); 다이아몬드 2개 도는 중(둘 다 약 20000 step). 우리 방법 학습 시험: `s29b`(seed 1)의 **첫 가설이 "석탄을 캐서 torch를 만들고 화로 옆 벽에 놓은 뒤 smelt"** — rule 쪽으로 감, rollout 도는 중. `s29a`: 첫 실험 Unclear(뜻 없는 가설, 앞 줄에서 고친 것), 둘째 도는 중. 새 문제: **실험 하나에 22분**. rollout이 결과가 안 나와도 window 6000 step 끝까지 가며 같은 smelt를 9번 되풀이(한 번 실패에 500~800 step). 고침: 시험하는 명령이 occurrence 뒤로 2번 실패하면 rollout을 끝냄(`loop.stop_after_failed_work: 2`). `s30a` loop는 이 수정 전이라 첫 실험 뒤 멈추고, tag `batch-1225-s31`로 같은 첫 에피소드에서 loop만 다시 검(store `wk_s31a_sm`).

- 12-25 01:20 [30분 점검] **판정 쪽 버그 찾음(오늘 가장 큰 것)**: 우리 방법의 실험이 전부 "Unclear / NOT TESTED"로 끝남(`s29a` 1번, `s29b` 1번, `s31a` 3번; `s31a`는 같은 후보 "wooden pickaxe를 손에"를 4번째 시험 중이었음). 원인: 실험이 가설의 작업을 했는지를 attack 턴의 화면에서만 찾음 → smelt 명령은 작업으로 세지 않음 → 매번 "작업이 0턴" → 시험 안 됨으로 읽고 같은 후보를 다시 시험. 12-24 오후의 "occurrence가 None" 문제와 같은 뿌리. 고침: 아이템 이름이 든 smelt/craft 명령은 판정 없이 그 작업으로 셈(`Loop.object_turns`). `s29a/b`, `s31a`의 loop는 이 버그가 있어 멈춤(각 $1~2). tag `batch-1225-s32`: 끝난 첫 에피소드 둘(seed 0, 1)에서 loop만 다시 검(store `wk_s32a_sm`, `wk_s32b_sm`). 후보 목록은 실행마다 다름: seed 0에서는 "화로 옆에 torch 없음"이 두 번 다 들어감(5/6번째, 8/9번째), seed 1에서는 "light level 0인 곳 → 밝은 곳으로"가 1번째. `dark_wear` 다이아몬드: 기억 없음 24048 step째, 사람이 쓴 world knowledge 24848 step째(어두움 35, 닳음 67), 둘 다 도는 중. [겹친 원인] 아직 Refuted가 하나도 안 나와 사례 없음; 후보 목록에 쓸모없는 것(체력, 배고픔, 경험치)이 섞여 "전부 한꺼번에 적용"은 후보를 추린 뒤라야 가능.

- 12-25 01:45 [30분 점검] 판정 버그 수정 확인: `s32a`(seed 0)의 첫 실험이 **Refuted 0/3**으로 13분에 끝남("wooden pickaxe를 손에 들고 smelt" — 틀린 후보를 옳게 버림; "set-up holding at the work and work done in 3"). 지금 둘째 후보("hotbar 둘째 칸을 고르고 smelt") 시험 중; torch 후보는 뒤쪽. `s32b`(seed 1): 첫 실험 Unclear(지상의 햇빛 light 15에서 smelt, fuel birch_planks; 3 rollout 중 1개만 작업을 했고 그때 아직 지하였음), 같은 후보를 다시 시험 중. `dark_wear` 다이아몬드: 기억 없음 27623 step째, 사람이 쓴 world knowledge 33584 step째, 도는 중. [겹친 원인] `s32b`가 실제 사례가 될 것: 가설은 "밝은 곳"으로 방향은 맞지만 (가) 이 world의 rule은 햇빛이 아니라 화로 옆 블록의 빛(torch)이고 (나) fuel이 판자라 석탄 rule에도 걸림 → 햇빛에서 해도 안 나옴 → "밝기" 가설이 Refuted로 저장될 것. `s32a`는 석탄을 쓰고 위가 열려 있어 torch 하나로 풀리는 겹치지 않은 경우.

- 12-25 02:15 [30분 점검] 우리 방법 `s32a`(seed 0): 실험 3개 연달아 **Refuted 0/3**(wooden pickaxe를 손에 / hotbar 둘째 칸 / 하늘을 보고), 각 7~13분; 넷째("화로 옆에 oak planks 블록") 시험 중. `s32b`(seed 1): **"지상의 햇빛 light 15에서 smelt" Refuted 0/3**(둘째 시도에서 set-up이 유지된 rollout 2개) — 예상한 겹친 경우(rule은 화로 옆 블록의 빛, 게다가 fuel이 판자). 그 뒤 "화로 옆에 dirt 블록" 시험 중. `dark_wear` 사람이 쓴 world knowledge 다이아몬드 **끝남, 실패 34784 step**($6.56; 닳음 97번, 어두움 36번): 돌 곡괭이를 다시 만들 cobblestone을 못 얻고 닳은 wooden pickaxe 6개 사이를 오가다 진전 없음으로 끝남; "no room to put the crafting_table down" 7번(`s28`은 파고 놓기의 equip 오류를 고치기 전 코드). 고친 코드로 그 행만 다시 검(tag `batch-1225-s33`). 기억 없음 다이아몬드 31715 step째.

- 12-25 02:45 [30분 점검] 우리 방법 `s32a`(seed 0): 실험 5개 모두 Refuted 0/3(…/ 화로 옆에 oak planks 블록 / 화로 옆에 crafting table), 여섯째로 넘어감; torch 후보는 아직. `s32b`(seed 1): "화로 옆에 dirt 블록" Unclear 한 번 뒤 Refuted 0/3. rollout 충돌 2번은 다시 돌아 끝남. `dark_wear` 다이아몬드: 사람이 쓴 world knowledge 다시 건 것(`s33`) 7699 step째; 기억 없음 37138 step째. 새 문제 없음. [겹친 원인] 새 사례 없음; 02:15의 설계 안(틀림 뒤에 같은 속성의 다른 방법을 먼저 시험, 끝까지 안 되면 묶어서 적용) 유지, torch 후보의 판정을 본 뒤 구현.

- 12-25 03:15 [30분 점검] **우리 방법이 `smelter`의 불빛 rule을 찾음** (`s32a`, seed 0, task `o1_iron_00`, 여섯째 실험): "화로 옆에 torch가 서 있을 때 smelt iron_ingot fuel coal → iron_ingot" **Supported: set-up 있을 때 3 rollout 중 2, 없을 때 3 중 0(같은 작업 18턴)**; rollout에서 task도 성공. 일반화 문장도 저장: "Gaining a metal ingot from smelting follows when an external heat source holds adjacent to the furnace." 앞의 다섯 후보는 모두 Refuted 0/3. 비용: 첫 에피소드 $2.84 + loop $7.72(Designer $1.52, rollout 21개 $6.20), loop 시간 1시간 55분. store `batches/1225-s32/run_data/memory/wk_s32a_sm.json`. `s32b`(seed 1, fuel이 판자): 햇빛·dirt 후보 Refuted, 여섯째("위가 돌 천장") 시험 중. 새로 건 것(같은 tag `batch-1225-s32`): **배운 world knowledge가 못 본 task·다른 seed에서 쓰이는지** — `smelter`, seed offset 1, 2배, 철(`o1_iron_01`)·다이아몬드(`o1_diamond_05`) x (우리 store / 기억 없음 / 사람이 쓴 world knowledge). `dark_wear` 사람이 쓴 world knowledge 다이아몬드 다시 건 것 16402 step째.

- 12-25 03:45 [30분 점검] 끝난 것 없음. transfer 시험(`smelter`, seed offset 1, 2배) 철 3행 도는 중: 기억 없음 10932 step째(불빛 rule 33번 걸림), 우리 store 7773 step째, 사람이 쓴 world knowledge 5812 step째; 다이아몬드 3행은 대기. `s32b`(seed 1, fuel 판자) 학습: 여섯 후보째 Refuted(햇빛, dirt, 돌 천장 …), 일곱째 시험 중. `dark_wear` 사람이 쓴 world knowledge 다이아몬드 23327 step째. [겹친 원인] 구현 둘(commit, 아직 실행 안 함): ① "바꿔 볼 것" 후보에 **명령이 고른 것**(어느 fuel, 어느 재료)을 넣음 — 지금까지 "명령 자체는 빼라"고 해서 fuel이 후보에 아예 없었음, 석탄 rule을 찾을 길이 없었음(`contrast.CHANGEABLE`). ② 한 실패 지점에서 하나씩 바꾼 가설이 4개 Refuted되면 다음 실험은 **여러 개를 함께 바꿈**(`loop.combine_after: 4`, `ours_loop.py`). `s32b`가 끝나면 같은 첫 에피소드에서 이 코드로 loop를 다시 돌려 비교.

- 12-25 04:15 [30분 점검] 끝난 것 없음. transfer 시험 철 3행(`smelter`, seed offset 1): 기억 없음 21382 step째(불빛 rule 89번), 우리 store 13053 step째(어두운 곳에서 torch를 놓음), 사람이 쓴 world knowledge 10931 step째. `s32b`(fuel 판자, 하나씩만) 일곱 후보 Refuted, 여덟째 시험 중. `dark_wear` 사람이 쓴 world knowledge 다이아몬드 32307 step째. 새로 건 것: tag `batch-1225-s34`, `s32b`와 같은 첫 에피소드에서 새 코드(명령이 고른 것도 후보, 4개 Refuted 뒤 함께 바꾸기)로 loop만 돌림(store `wk_s34b_sm`).

- 12-25 04:45 [30분 점검] transfer 시험(`smelter`, seed offset 1, 2배) 철: **기억 없음 FAIL 24002**($2.32; 불빛 rule 104번, 닳음 53번); 우리 store 16741 step째·사람이 쓴 world knowledge 17264 step째, 둘 다 불빛 rule에 한 번도 안 걸리고 도는 중. 다이아몬드 행 시작(우리 store 4547 step째). `s32b`(하나씩만): 여덟 후보 Refuted, 아홉째 시험 중. `s34b`(새 코드, 같은 첫 에피소드): 첫 가설이 "torch로 밝힌 곳에서, fuel birch_planks로 smelt" — 불빛은 맞고 fuel이 겹쳐 막히는 경우, 판정 대기. `dark_wear` 사람이 쓴 world knowledge 다이아몬드 35688 step째(지난번 멈춘 34784를 넘김).

- 12-25 05:15 [30분 점검] **`dark_wear`(어두우면 돌·광석이 안 나옴 + 곡괭이 닳음 + 석탄 제련) 확정 — 세 번째 world.** seed 0, 2배: 기억 없음 돌 FAIL 14400 / 철 FAIL 24000 / 다이아몬드 FAIL 41063(진전 없음으로 끝, $9.94; 어두움 62번, 닳음 236번, 석탄 제련 18번); 사람이 쓴 world knowledge 돌 OK 1979 / 철 OK 12638 / **다이아몬드 OK 37443**($6.25, 고친 코드 `s33`). transfer 시험(`smelter`, seed offset 1) 철: 기억 없음 FAIL; 사람이 쓴 world knowledge 23944/24000 step째로 시간이 거의 다 됨(불빛 8번, 닳음 49번); 우리 store 20192 step째(불빛 0번, 닳음 89번) — 이 seed는 닳음 rule 쪽에서 오래 걸림. `s32b`(하나씩만, fuel 판자) **끝: 가설 10개 모두 지지 없음**($ 미집계). `s34b`(묶기 코드): 첫 가설 "torch + fuel birch_planks" Unclear(3 rollout 중 torch를 실제로 놓은 것이 1개), 다시 시험 중. 후보 목록 10개에 fuel 없음을 확인 → 고침: 실패한 명령이 이름 붙인 것(fuel 등)이 모든 턴에서 같으면 판정 없이 후보 맨 앞에 넣음(`ours_loop.py`). 다만 `s29b` 첫 에피소드는 smelt에 coal 5번, birch_planks 3번을 섞어 써서 이 규칙으로는 안 잡힘 — 묶기 단계가 기록에서 coal을 보고 고르는지 `s34b`에서 봄.

- 12-25 05:45 [30분 점검] transfer 시험(`smelter`, seed offset 1, 2배; 우리 store = `wk_s32a_sm`, 철 task 하나에서 배운 불빛 rule): **다이아몬드 `o1_diamond_05`: 우리 store OK 12491 step($2.57)**, 기억 없음 5860 step째·사람이 쓴 world knowledge 4484 step째 도는 중. 철 `o1_iron_01`: **세 행 모두 FAIL 24000**(기억 없음: 불빛 104번; 사람이 쓴 world knowledge: 불빛 8번, 닳음 49번, $4.92; 우리 store: 불빛 0번, 닳음 121번, $5.47) → 이 task·seed는 사람이 쓴 world knowledge도 시간 안에 못 풀어 비교에 못 씀(철 제한 24000이 닳음 rule 아래서 빠듯함). `s34b`(묶기 코드, fuel 판자): "torch + birch_planks" Unclear → Refuted 0/3 → 셋째 실험 중, 아직 묶기(Refuted 4개 뒤)에 안 닿음. [겹친 원인] 우리 store는 불빛 rule만 알고 닳음 rule은 모름: 닳음은 막지 않고 느리게만 해서 "못 얻은 milestone"이 안 생김 → 지금의 실패 지점 정의로는 배울 계기가 없음(시간 초과로만 드러남).

- 12-25 06:15 [30분 점검] transfer 시험 다이아몬드(`smelter`, seed offset 1): 우리 store OK 12491; 기억 없음 12197 step째(닳음 32번, 열린 위쪽 rule 10번), 사람이 쓴 world knowledge 12097 step째, 도는 중. `s34b`(묶기 코드): Refuted 3개("torch + birch_planks" 두 번, "주변을 파서 넓힘"). 버그: Unclear(NOT TESTED)였던 가설이 다음 시도에서 Refuted된 뒤에도 "다시 시험"으로 한 번 더 돎(40분 낭비) → 고침(판정이 난 문장은 다시 시험 목록에서 뺌). Refuted 하나 더면 묶기 단계.

- 12-25 06:30 [사용자] (연료를 명령 기록에서 뽑아 후보에 넣겠다는 계획에) "연료라는 특이 케이스를 위한 절차를 하나 추가한다는 뜻임? 이게 논문의 방향과 맞다고 생각해서?", "스스로 좀 판단을 하라는거임 말이 안되보이는걸 하고 있길래". [스스로 정한 것] ① 05:15에 넣은 "실패한 명령이 이름 붙인 것을 후보 맨 앞에" 절차를 **뺌**(한 사례용). ② 방법 코드(`experiments/ours_loop.py`)에 들어가 있던 게임 이름(`("smelt", "craft")`, 화로·작업대 문구)을 **domain 쪽으로 옮김**: `Domain.asks_for(turn)`(명령이 이름으로 요구한 아이템), `Domain.works_on(turn)`(그 명령이 작업하는 대상); 방법은 묻기만 함. ③ 화면에서 후보를 뽑는 지시문의 연료 예시를 지우고 "명령이 쓰거나 소모한 것이 턴마다 같았으면 후보"라는 일반 문장만 남김. 기준(메모리 `no-case-specific-patches`): 방법의 변경은 draft의 formulation(rule = step, observation의 property에 대한 condition, outcome)으로 설명되는 일반 규칙이어야 하고, 한 사례를 통과시키는 절차는 넣지 않음. 남은 것으로 판단 대기: `loop.combine_after: 4`의 숫자와 묶는 기준(임의로 정함).

- 12-25 06:35 [사용자] world knowledge를 언제 주고 어떻게 관리하는가; "방법론의 한계로 적을 것이 아니라 풀어야하는거지"; (행동마다 칸 하나에 조건이 쌓이는 방식 제안에) "좋을지도 이런식으로 여러가지를 테스트하면서 고치는게 내가 말한 방법론의 개선이었어". 지금까지: store는 판정 난 문장의 목록, agent에게 매 턴 Supported 전부, Designer에게 Supported+Refuted 전부; 고르기·합치기·고치기 없음. [스스로 정한 것, 구현] **world knowledge를 step(결과 "gain <item>")별로 묶음**(`memory/world_knowledge.py` `by_step`, 파일 형식은 그대로): step마다 confirmed(그 situation에서 결과가 나옴)와 alone not enough(그것 하나만 바꿨을 때 안 나옴 = 필요 없다는 뜻이 아님). Designer 지시(`hypothesis.STEPS`): 그 step의 confirmed는 항상 지킨 채 새 조건을 시험; "alone not enough"가 둘 이상이고 한 실험에서 함께 지켜진 적이 없으면 다음 가설은 그것들을 함께 지킴; 이미 함께 시험한 묶음은 다시 안 함. agent에게는 step별로 "to gain X: first <situation>; then <action>", 그리고 계획에서 아직 남은 sub-goal의 step만(`executor.knowledge_by_subgoal`, q25에서 켬). 05:15~06:15에 넣었던 `loop.combine_after`(임의의 4)는 **뺌**; 그 코드로 돌던 `s34b` loop는 멈춤(Refuted 3개까지 감). transfer 시험 다이아몬드(`smelter`, seed offset 1): **우리 store OK 12491, 사람이 쓴 world knowledge OK 15193**, 기억 없음 14822 step째(제련 단계, 열린 위쪽 rule 10번) 도는 중.

- 12-25 06:45 [30분 점검] 끝난 것 없음(건 지 10분). `s35b`(step별 world knowledge 코드, fuel이 판자인 겹친 경우): 첫 가설 "놓은 torch로 light > 0인 곳에서 smelt", rollout 도는 중. transfer 시험 다이아몬드 기억 없음 16748 step째(제련 단계, 열린 위쪽 rule 10번, 닳음 52번). 새 문제 없음.

- 12-25 07:15 [30분 점검] [사용자] "난 화면만 보라 한적은 없음 기록 + 화면이지", "당연히 활용가능한건 다 봐야지" → 가설 단계에 실패한 시도의 기록에서 "이 작업을 이미 어떤 식으로 해 봤는가"를 넣음(`Loop.tried`, `hypothesis.TRIED`; 예: smelt fuel birch_planks x3 light 0~4 / fuel coal x5 light 0); `s35b`는 그 전 코드라 멈추고 tag `batch-1225-s36`으로 같은 첫 에피소드에서 다시 검(06:50, store `wk_s36b_sm`). 지금: 첫 실험("넓은 곳으로 나가 smelt, fuel birch_planks") rollout 20분째. transfer 시험 다이아몬드 기억 없음 21281 step째(제련 단계). 새 문제 없음.

- 12-25 07:45 [30분 점검] transfer 시험 다이아몬드(`smelter`, seed offset 1, 2배) 끝: **기억 없음도 OK 25045 step**($5.60; 열린 위쪽 rule 10번, 닳음 111번 뒤에 풂), 우리 store OK 12491($2.57), 사람이 쓴 world knowledge OK 15193($2.51) → 이 seed의 다이아몬드는 성공 여부로는 안 갈리고 step 수로만 갈림(기억 없음이 2배). 철은 세 행 모두 FAIL(앞 줄). `s36b`(겹친 경우): 첫 후보 "넓은 곳으로 나가 smelt"가 Unclear 두 번(rollout이 넓은 곳에 닿지 못함: 다시 시작 지점이 좁은 틈 안), 세 번째 시험 중 — 50분째 쓸모없는 후보 하나에 머묾.

- 12-25 08:15 [30분 점검] `s36b`(겹친 경우): "넓은 곳" 후보가 세 번째에 Refuted 0/3(총 53분). 넷째 실험: "석탄 광석을 캐서 torch를 만들어 놓고 smelt, fuel birch_planks" — 불빛 쪽으로 옴, fuel은 아직 판자(캔 석탄을 torch에 씀). 판정 대기. 다른 에피소드 없음(transfer 시험 6개는 모두 끝남). 고침(다음 실행부터): ① 아직 시험 안 한 조건 가운데 set-up에 드는 명령이 적은 것부터 시험(`hypothesis.STEPS`), ② set-up에 닿지 못한 가설의 재시험은 한 번만(`retest_max: 1`).

- 12-25 08:45 [30분 점검] `dark_wear`에서 우리 방법 학습 시험(`s37b`, `o1_stone_00`, seed 0): **첫 에피소드가 기억 없이 1746 step에 성공**($0.12) → 배울 실패가 없음. 이 돌 task는 지상의 낮빛에서 돌을 캐면 끝나 어두움 rule에 안 걸림(확정 때 쓴 `o1_stone_01`은 기억 없음이 실패했음: task·시작 지점에 따라 다름). 같은 batch로 철 task(`o1_iron_00`, store `wk_s37c_dw`)를 다시 검. `s36b`(화로 world, 겹친 경우): torch 실험 Unclear(rollout 셋 다 빛을 못 만듦: 다시 시작 지점에 석탄·torch가 없어 캐서 만들어야 함), 한 번 더 시험 중(지시가 11단계로 길어짐).

- 12-25 09:20 [30분 점검] `s36b`(화로 world, 겹친 경우): torch 실험이 Unclear 두 번 더(총 6개 실험, 2시간 25분, 판정 난 것은 "넓은 곳" Refuted 하나). 원인: 다시 시작 지점에 석탄·torch가 없어 set-up이 11단계("16칸 올라가 석탄 광석을 캐고 torch를 만들어 …")이고 rollout이 거기 닿지 못함. 같은 에피소드의 앞쪽 save에서는 agent가 석탄을 갖고 있었음. 고침(일반 규칙): **가설이 set-up에 필요한 것을 agent가 갖고 있던 앞쪽 save에서 실험을 시작할 수 있음** — <restart>에 서로 다른 소지품 구성의 최근 save 5개를 함께 보여 주고, 가설이 `start_step`으로 고름(`loop.earlier_restarts: 5`, `ours_loop.py`, `hypothesis.STEPS`). `s36b`는 멈추고 tag `batch-1225-s38`로 같은 첫 에피소드에서 다시 검(store `wk_s38b_sm`). `dark_wear` 학습 시험(`s37c`, 철 task): 첫 에피소드 8136 step째.

- 12-25 09:45 [30분 점검] `s38b`(화로 world, 겹친 경우, 새 규칙 넷): 실험이 빨라짐(8~10분) — "손에 cobblestone" Refuted 0/3, "화로 옆에 dirt" Refuted 0/3, 셋째는 그 둘을 함께("dirt를 놓고 cobblestone을 들고 smelt"): 묶기 규칙이 돌지만 쓸모없는 둘을 묶음. 불빛·연료 쪽은 아직(set-up이 긴 쪽이라 뒤로 감). `dark_wear` 학습 시험(`s37c`, 철): 첫 에피소드 13788 step째. 새 문제 없음.

- 12-25 10:20 [30분 점검] `s38b`(겹친 경우): 실험 4개 모두 Refuted 0/3, 55분(cobblestone을 손에 / 옆에 dirt / 그 둘 함께 / 옆에 crafting table) — "싼 것부터"가 쓸모없는 후보를 앞세우고, 묶기가 쓸모없는 둘을 묶음. [스스로 정한 것] 순서 규칙을 바꿈: **그 조건이 이런 작업에 관계있을 가능성(주어진 것 전부와 일반 지식으로 Designer가 판단)이 먼저, 비슷하면 set-up이 싼 것**; 묶기는 근거가 있는 조건끼리만(작업이 의존할 만한 것이거나, <tried>의 묶음 사이에서 달랐던 것, gains와의 비교에서 나온 것) — "늘 같았다"는 것만이 근거인 둘은 묶지 않음. `s38b`는 멈추고 tag `batch-1225-s39`로 다시 검(store `wk_s39b_sm`). `dark_wear` 학습 시험(`s37c`): 첫 에피소드 도는 중.

- 12-25 10:45 [30분 점검] `s39b`(화로 world, 겹친 경우, 가능성 먼저 규칙): 첫 실험("위의 돌 천장을 깨고 smelt") Unclear 0/3, 25분(3 rollout 중 set-up이 유지된 것 1개). `dark_wear` 학습 시험(`s37c`, 철 `o1_iron_00`, seed 0): 첫 에피소드 끝(실패, 24000 step, $4.95), loop 시작 10:42. 새 문제 없음.

- 12-25 11:20 [30분 점검] **버그 찾음(`dark_wear` 학습 시험 `s37c`)**: 첫 에피소드에서 agent가 어둠 속에서 철광석을 17번 캐고 아무것도 못 얻었는데(`rule_hits`: B1 iron_ore 17, B1 stone 25, W1 79), loop는 "no turn worked on a source of iron_ore: not a failure to learn from"로 끝냄. 원인: 무엇을 캤는지 화면으로 읽는 단계가 작업 턴의 **앞에서 80개**(T7~T128, 나무 베기)만 봄 — 주석은 "the latest"인데 코드가 앞쪽을 자름. 고침(뒤에서 80개, 캐시 파일 이름도 바꿔 옛 판정을 안 읽게 함). tag `batch-1225-s40`로 같은 첫 에피소드에서 loop만 다시 검(store `wk_s40_dw`). `s39b`(화로 world, 겹친 경우): "천장을 깨고 smelt" Refuted 0/3(둘째 시도), 셋째 실험 중.

- 12-25 11:50 [30분 점검] `s40`(dark_wear, loop만 다시): 화면 단계는 고쳐짐("worked on a source of iron_ore in 36 of 80 turns"), 그러나 **첫 에피소드의 world save가 모두 0 byte** — 앞선 `s37c`의 loop가 버그로 "배울 실패 아님"으로 끝나자 phase1이 save를 비움(`drop_worlds`, 끝난 loop의 save를 지우는 정상 동작). 그래서 다시 시작 지점이 step 0이 됨 → `s40` 멈춤. `MM_KEEP_SAVES=1`이면 save를 비우지 않게 하고(방법 디버깅용), tag `batch-1225-s41`로 첫 에피소드부터 다시 검(store `wk_s41_dw`, 약 2시간·$5 다시 듦). `s39b`(화로 world, 겹친 경우): "주변을 넓게 파고 smelt" Unclear, 넷째 실험 "5칸 올라가 풀밭으로 나가 smelt" 중 — <differences>가 "cobblestone을 얻은 턴은 밝았고 실패한 턴 44개는 light 0~3"을 냄.

- 12-25 12:25 [30분 점검] `s39b`(화로 world, 겹친 경우): 2시간에 실험 4개, 판정은 Refuted 1 / Unclear 3 — 지상으로 나가는 set-up을 rollout이 못 해냄. 방법 디버깅용 짧은 task를 만듦(논문 결과 아님): `sh_mx_iron_ingot`, 지하의 막힌 어두운 방에서 furnace·iron_ore·birch_planks·coal·torch를 들고 시작(`configs/starts/mx_smelt_room.txt`, `configs/suites/worlds/short_mx.yaml`, 제한 1500 step). tag `batch-1225-s42`, store `wk_s42_mx`, 12:15 시작: 첫 턴에 coal로 smelt → 실패(불빛 rule). `dark_wear` 학습 시험(`s41`): 첫 에피소드 3510 step째.

- 12-25 12:55 [30분 점검] 디버깅용 짧은 task: `s42`는 agent가 손에 있던 torch를 놓고 coal로 smelt해 스스로 성공(1412 step, $0.26) → 배울 실패 없음. 시작 상태를 바꿈(torch 없음, coal 2 + stick 4: torch는 만들어야 하고 coal을 연료와 나눠 써야 함, 제한 1200 step). `s43`(tag `batch-1225-s43`, store `wk_s43_mx`): 첫 에피소드 실패(coal로 smelt 두 번, 둘 다 불빛 rule에 걸림, 1202 step, $0.24), loop 시작 12:53. `s39b`(실제 task, 겹친 경우): 다섯째 실험도 Unclear(2시간 40분에 판정 1개) — 작은 방 결과를 본 뒤 멈출지 정함. `dark_wear` 학습 시험(`s41`): 첫 에피소드 7890 step째.

- 12-25 13:20 [30분 점검] **버그 찾음(작은 방 `s43`)**: 실패한 에피소드인데 loop가 "every milestone held"로 3분 만에 끝남. 원인: milestone 목록이 iron_ore에서 끝남(첫 답이 raw_iron을 넣었고 이 버전에 없는 id라 다시 물었더니 마지막 단계가 빠짐). 고침: **task의 target은 정의상 milestone — 답에 없으면 목록 끝에 붙임**(`ensure_milestones`). tag `batch-1225-s44`로 같은 첫 에피소드에서 loop만 다시 검(save는 `MM_KEEP_SAVES`로 남아 있음, store `wk_s44_mx`). `s39b`(실제 task, 겹친 경우): 실험 7개 중 Unclear 6 — 3시간에 판정 1개, 멈춤(결과 폴더는 둠). `dark_wear` 학습 시험(`s41`): 첫 에피소드 12555 step째.

- 12-25 13:50 [30분 점검] 작은 방 `s44`: 30분에 실험 2개. e1 "birch_planks를 연료로" Refuted 0/3. **e2 "torch를 만들어 옆에 놓고 coal로 smelt": set-up 있으면 3/3, 없으면 0/3** — 재료 배분도 맞음(coal 1로 torch, 남은 coal로 연료). 그런데 판정이 "Unclear": 반대쪽 rollout은 실패한 작업 2번 뒤 멈추는데(`stop_after_failed_work: 2`) 판정은 rollout마다 3턴을 요구(`other_side_turns: 3`) → 두 설정이 어긋난 버그. 고침(요구 턴 수 = 둘 중 작은 값). tag `batch-1225-s45`로 다시 검(store `wk_s45_mx`). `dark_wear` 학습 시험(`s41`): 첫 에피소드 17625 step째.

- 12-25 14:20 [30분 점검] 작은 방 `s45`(판정 버그 고친 뒤): 이번에는 가설 순서가 달라짐 — "birch_planks 연료" Refuted, "furnace를 손에 들고" Refuted, 셋째 "옆에 cobblestone"; 후보 목록 셋째에 있는 "light 0"을 건너뜀. 같은 입력에서 `s44`는 둘째에 torch를 시험해 3/3을 냈음 → 순서가 실행마다 흔들림(가능성 먼저 규칙이 문장으로만 있어 지켜지지 않음). 고침: 가설을 내기 전에 **열린 후보 전부를 놓고 따져 적게 함**(JSON 첫 필드 `weighed`: 조건, 이 작업이 왜 거기에 달릴 수 있는지, 가능성 high/medium/low, set-up 명령 수) — 그 뒤 순서 규칙의 첫째를 고름; 기록에 남음. `s45` 멈추고 tag `batch-1225-s46`로 다시 검(store `wk_s46_mx`). `dark_wear` 학습 시험(`s41`): 첫 에피소드 도는 중.

- 12-25 14:35 [30분 점검] 작은 방 `s46`(후보를 따져 적는 단계): 적힌 것을 읽으니 **"밝은 곳/광원: no reason, low, 명령 10개"** — 모델의 일반 지식(보통 smelt는 빛과 무관)이 바로 hidden rule을 뒤로 밀어냄. 12-25 10:20에 넣은 "일반 지식으로 가능성 판단"이 틀린 기준이었음: 찾는 rule은 정의상 일반 지식에 없는 것. 고침: 순서는 **관측이 보여 주는 것**으로 — 관측이 직접 보고하는 속성(행의 필드, 화면)이 실패한 작업에서 범위의 끝 값이거나 다른 작업이 된 곳과 다르면 높게, <tried>에서 바꿔 봤는데도 안 된 것은 다른 것과 묶음, 주변에 임의의 물건이 없다는 것뿐인 후보는 낮게; set-up 명령 수는 agent가 가진 것·만들 수 있는 것으로 셈. `s46` 멈추고 tag `batch-1225-s47`(store `wk_s47_mx`).

- 12-25 14:50 [30분 점검] 작은 방 `s47`(관측으로 순서 정함): 첫 가설이 "빛이 있는 곳에서 coal로 smelt", rollout 셋 모두 iron_ingot을 얻음. 그런데 판정 "Unclear 0/6": 가설의 situation이 "light above 0, **holding a stone pickaxe**, inventory has …"였고 rollout은 torch를 놓느라 손에 torch를 들고 있어, set-up 유지 검사가 셋 다 "유지 안 됨"으로 읽음. 고침: situation에는 **시험하는 조건(실패한 작업과 다르게 만드는 것)만** 적음 — 원래부터 그랬던 배경(손, 인벤토리, 서 있는 곳)은 넣지 않음. `s47` 멈추고 tag `batch-1225-s48`(store `wk_s48_mx`). `dark_wear` 학습 시험(`s41`): 첫 에피소드 끝(실패, 24000 step, $5.31), loop 14:20 시작, 첫 실험 중.

- 12-25 14:55 `dark_wear` 학습 시험 `s41`의 loop는 11:45에 얼린 옛 코드(일반 지식으로 순서)라 첫 실험이 "돌 옆에 dirt를 놓고 캔다"였음(실패 지점 cobblestone 8) → 멈추고, 남겨 둔 save로 지금 코드에서 loop만 다시 검(tag `batch-1225-s49`, store `wk_s49_dw`).

- 12-25 15:20 [30분 점검] **작은 방 `s48`: 첫 실험에서 Supported** — "In light above 0, doing smelt iron_ingot leads to gain iron_ingot": set-up 있으면 3/3, 없으면 0/3(6턴), 9분; Generalized "Smelting a refined metal ingot follows when ambient illumination greater than zero holds at the workstation"; store `batches/1225-s48/run_data/memory/wk_s48_mx.json`. `dark_wear` `s49`(지금 코드): 실패 지점 cobblestone 3, 첫 가설이 "In light above 0 at a gray stone block, attacking … leads to gain cobblestone"(옳은 방향), 그러나 Unclear — rollout이 지상으로 올라가려는 `up`이 5번 실패("the block above your head did not break": 닳은 wooden pickaxe, 곡괭이 닳음 rule과 겹침). 둘째 시도 중. 겹친 경우용 변형 `sh_mx2_iron_ingot`(coal 1개 + 벽에 coal ore, planks 16)을 만들어 검(tag `batch-1225-s50`, store `wk_s50_mx2`).

- 12-25 15:50 [30분 점검] 작은 방 겹친 변형 `s50`(coal 1개): 첫 에피소드 실패(coal로 smelt 2번, $0.16). loop e1 "light above 0": 하나뿐인 coal로 torch를 만들고 **연료를 birch_planks로 바꿔** smelt → Refuted 0/3(옳은 rule이 버려짐: 08:15에 걱정한 재료 다툼 그대로). 그 뒤 "옆에 cobblestone"(Refuted), "옆에 dirt" — 따진 목록에 "light + coal"이 없음, <untried>에 있다는 것만으로 "high". 고침(`hypothesis.STEPS`): **한 번에 하나만 바꿈** — 작업은 실패한 시도와 같은 방식 그대로, set-up이 작업에 필요한 것을 써 버리면 먼저 더 구함, 작업을 set-up에 맞춰 바꾸지 않음; 작업을 다르게 해서 난 판정은 원래 작업과의 조합에 대해 아무것도 말하지 않으므로 그 조합은 열려 있음; <untried>에 있다는 것은 관측이 아님. `s50` loop 멈추고 tag `batch-1225-s51`로 같은 첫 에피소드에서 다시 검(store `wk_s51_mx2`). `dark_wear` `s49`: light 가설이 두 번 Unclear(`up`이 실패: 머리 위 블록이 안 깨짐), 셋째 시도 중.

- 12-25 16:15 [30분 점검] 작은 방 겹친 변형 `s51`(한 번에 하나만 바꿈): 연료는 coal 그대로 둠(고친 것이 지켜짐). 빛을 얻는 방법으로 "지상까지 올라감"을 골라 두 번 Unclear(`up`이 놓을 cobblestone이 모자라 9~11칸에서 멈춤), 셋째는 cobblestone 25개를 먼저 모으게 지시를 고침. `dark_wear` `s49`: light 가설 세 번 Unclear, 넷째 시도 — 지시가 매번 달라짐(새 wooden pickaxe를 만들고 올라감 → dirt 8개로 8칸 → 7칸 올라가 벽을 캠). 두 실행 모두 "빛 = 지상으로 올라감"의 set-up에서 막힘; 새 버그는 없음, 그대로 둠.

- 12-25 16:50 [30분 점검] 두 실행 모두 "빛 = 지상으로 올라감" set-up에서 네 번씩 Unclear(`s51` 작은 방 e1~e4, `s49` dark_wear e1~e4; 한 번에 15~30분). dark_wear 첫 에피소드에서 agent는 앞쪽 save에서 지상의 낮빛에 서 있었는데, 앞쪽 save 목록이 소지품만 보여 줘서 고를 근거가 없었음. 고침: (1) 다시 시작 지점과 앞쪽 save 줄에 **서 있던 곳의 상태(light, can_see_sky)**를 함께 적고, 소지품뿐 아니라 그 상태가 다른 save도 목록에 넣음(8개) — 시험할 조건이 이미 성립해 있던 save에서 시작할 수 있음; (2) 같은 조건의 set-up이 두 번 성립하지 못했으면 다음에는 **그 조건을 만드는 다른 방법**을 씀, 같은 방법을 세 번째로 고치지 않음. 둘 다 멈추고 tag `batch-1225-s52`로 다시 검(store `wk_s52_mx2`, `wk_s52_dw`).

- 12-25 17:15 [30분 점검] `s52` 두 loop 도는 중, 판정 전. 작은 방 겹친 변형: e1(coal ore를 캐고 torch를 만들어 놓고 coal로 smelt) rollout 셋 모두 smelt 성공(1408~1414 step), 반대쪽(어둠에서 coal로 smelt) 셋 중 둘 실패로 끝, 하나 남음; rollout 하나가 한 번 죽어 다시 돎(env server "done=True" 오류, 재시도로 넘어감). dark_wear: 빛 11이던 step 1600 save에서 시작한 rollout 셋이 돌을 캐는 중. 새 문제 없음.

- 12-25 17:45 [30분 점검] 작은 방 겹친 변형 `s52`: e1(coal ore를 캐고 torch를 놓고 coal로 smelt) **set-up 쪽 3/3 성공, 반대쪽 0/3** — 그런데 또 "Unclear": set-up 유지 검사가 situation의 문구("At the furnace that the smelt command puts down …")를 읽고 "furnace not yet placed"라며 셋 다 유지 안 됨으로 판정. 고침(`outcome_verdict`): **set-up 쪽 rollout이 모두 얻고 반대쪽이 하나도 못 얻었으면(같은 다시 시작 지점) 두 쪽의 결과로 Supported** — 유지 검사는 실패한 rollout을 시험으로 세지 않기 위한 것이지 깨끗한 양쪽 결과를 버리는 데 쓰지 않음. mx2 loop 멈추고 tag `batch-1225-s53`로 다시 검(store `wk_s53_mx2`). dark_wear `s52`: step 1600(빛 11)에서 시작한 rollout 셋이 6700~7600 step째, 판정 전(그대로 둠).

- 12-25 18:20 [30분 점검] 작은 방 겹친 변형 `s53`: e1(coal ore를 캐고 torch → coal로 smelt)이 이번에는 **Refuted 0/3** — 지시가 attack 35 step(지난번 45)이라 coal ore가 안 깨져 coal이 모자랐고, rollout의 agent가 연료를 birch_planks로 바꿔 smelt함; 지시에 없는 작업으로 "light"가 틀림 처리됨. 고침(`outcome_reading`): **실험 지시가 이름 붙이지 않은 인자로 한 명령은 그 가설의 시험으로 세지 않음**(다른 작업). 그 뒤 e2~e4는 "평평한 곳을 향해", "옆에 cobblestone". dark_wear `s52`: e1 Unclear, 78분 — 빛 11이던 save에서 시작했지만 그 자리에 돌이 없어 rollout이 지하로 내려가 어둠에서 캠. 둘 다 멈추고 tag `batch-1225-s54`로 다시 검.

- 12-25 18:30 `s54` 두 loop 시작(18:19). 첫 가설은 둘 다 "light above 0"이나 set-up은 다시 "올라감"(작은 방: up 16 + up 10; dark_wear: 새 wooden pickaxe를 만들고 up 16) — 같은 입력에서 `s52`는 "coal ore를 캐고 torch"/"빛 11이던 save"를 골랐음: 가설 단계의 선택이 실행마다 달라짐. 다시 걸 때마다 "set-up이 두 번 안 되면 다른 방법" 기록도 처음부터라, 이 두 실행은 **중간에 멈추지 않고 끝까지 둠**(버그가 아니면 고치려고 다시 걸지 않음).

- 12-25 18:45 [30분 점검] `s54`(멈추지 않고 두는 중). 작은 방 겹친 변형: "light above 0"을 "지상으로 올라감"으로 세 번째 시도 중(e1 up만, e2·e3 cobblestone 25개를 모은 뒤 up) — "set-up이 두 번 안 되면 다른 방법" 문장이 지켜지지 않음(e3가 같은 방법을 또 고침). dark_wear: e1(새 pickaxe + up 16) Unclear, e2는 빛 11이던 step 1600 save로 바꿈(한 번 실패 뒤 다른 길). 새 버그 없음.

- 12-25 19:20 [30분 점검] 작은 방 겹친 변형 `s54`: "지상으로 올라감" set-up을 다섯 번 고쳐 가며 되풀이(모두 Unclear, 55분) — 지시문의 "두 번 안 되면 다른 방법"이 지켜지지 않음. **프로그램이 지키게 함**(`ours_loop.experiment`): 시험이 성립하지 않은 실험이 두 번 이어지면 그 두 set-up 지시와 거기서 실패한 set-up 명령(`up`)을 "쓰지 말 것"으로 넘기고, 답이 그 명령을 또 쓰면 다시 물음(3번까지). mx2 loop만 멈추고 tag `batch-1225-s55`로 다시 검(store `wk_s55_mx2`). dark_wear `s54`는 그대로 도는 중(e2: 빛 11이던 save에서 시작, 판정 전).

- 12-25 19:45 [30분 점검] 작은 방 겹친 변형 `s55`(프로그램이 "다른 방법"을 요구): e1·e2 "올라감" Unclear → 로그 "two set-ups in a row did not come about: another way asked for (not: up)" → e3는 `up`을 쓰지 않음, 그러나 빛을 다른 방법(torch)으로 만드는 대신 **다른 후보**("stone pickaxe 말고 다른 것을 손에": equip stick → smelt)로 감, Unclear. 그대로 둠. dark_wear `s54`: e2(빛 11이던 save에서 시작) 65분째, 판정 전.

- 12-25 20:20 [30분 점검] 작은 방 겹친 변형 `s55`: "다른 방법" 요구 뒤 e3 "stick을 손에", e4 "cobblestone을 손에"(둘 다 Unclear), e5 "연료 birch_planks" — light 후보로 돌아오지 않음(조건을 내려놓고 싼 후보로 감). dark_wear `s54`: e2(빛 11이던 save) Unclear 68분, e3 "새 pickaxe를 만들고 아래로 판다". 고침: **조건은 그대로 두고 방법만 바꿈** — 가설이 같은 조건을 만드는 다른 방법들을 `other_ways`로 함께 내고(명령 수 순), 실험이 아무것도 시험하지 못하면 loop가 새 가설 없이 **같은 가설의 다음 방법**을 돌림(`fp.ways_left`). 둘 다 멈추고 tag `batch-1225-s56`으로 다시 검(store `wk_s56_mx2`, `wk_s56_dw`).

- 12-25 20:30 `s56` 두 loop 시작(20:18). 작은 방: 첫 가설 "In light above 0, doing smelt iron_ingot 1 fuel coal …", 방법은 올라감, `other_ways: []` — 가설 단계가 적은 이유: "하나뿐인 coal을 쓰지 않고 빛을 얻으려면 지상으로" (벽의 coal ore를 모름: 첫 에피소드의 화면에 안 잡혔을 수 있음) → 이 변형에서는 "올라감"이 agent가 아는 한 유일한 방법이고 판단은 합리적; 변형의 설계(지상까지 26칸) 문제. dark_wear: 첫 가설 "in light above 0, attacking a gray stone block …", 다른 방법 1개 적음(up 10).

- 12-25 20:45 [30분 점검] `s56`: "조건은 두고 방법만 바꿈"이 dark_wear에서 작동(로그 "same hypothesis, next way (0 left): use up 10 …") — 그러나 둘째 방법도 Unclear: `up`이 5번 "the block above your head did not break"(어두운 곳에서는 돌이 안 깨짐: 이 world의 rule 그대로; 다시 시작 지점이 y 51의 어둠 속이라 파서는 못 나옴). 이어서 "another way asked for (not: up)". 작은 방 겹친 변형 mx2는 설계가 잘못돼(지난 줄) 멈춤. **실제 겹친 경우를 지금 코드로 다시 검**: 화로 world seed 1의 끝난 첫 에피소드(birch_planks로 smelt하다 실패, 앞쪽 save에 coal), `batches/1225-s56`, store `wk_s56b_sm`, GPU 5.

- 12-25 21:15 [30분 점검] **화로 world 실제 겹친 경우 `s56b`(seed 1)**: e1 "With light above 0, smelting iron_ingot …"(동굴 밖 낮빛으로 걸어 나가 birch_planks로 smelt) Refuted 0/3, 10분. **e2가 둘을 묶음: "At the furnace, with light above 0, smelting iron_ingot using coal as fuel …"**(발치의 coal ore를 캐고 밖으로 나가 coal로 smelt), 21:02 시작, 판정 전. 오전의 `s32b`는 같은 에피소드에서 10개 가설 동안 묶지 못했음. dark_wear `s56`: light 가설 두 방법 모두 Unclear 뒤 다른 후보("height at most 16": 더 깊이 파 내려감)로 감, Unclear, 그 가설의 다음 방법 중.

- 12-25 21:50 [30분 점검] 화로 world 실제 겹친 경우 `s56b`: e2·e3 "light + coal"이 둘 다 Unclear — coal을 "발치의 coal ore"/"입구 기둥의 coal ore"를 캐서 얻으려 했으나 못 얻음(화면·기록에 그런 광석의 근거 없음); 앞쪽 save 목록에는 **coal을 들고 빛 10·11에 서 있던 save(step 8407, 8202)**가 있었는데 고르지 않음. 그 뒤 "다른 방법" 요구에 다른 후보("트인 바깥", birch_planks)로 감. 고침: `other_ways`의 각 방법이 `start_step`(목록의 save)을 가질 수 있고 loop가 그대로 씀; 지시문에 "근거 없이 가까이 있다고 본 것을 구하는 방법은 탐색이지 명령 몇 개가 아니다: 그것을 들고 있던 save에서 시작하는 방법 뒤에 둔다". `s56b` 멈추고 tag `batch-1225-s57`로 다시 검(store `wk_s57b_sm`). dark_wear `s56`: e5가 step 2450 save(빛 1)에서 "light above 0", 그대로 둠.

- 12-25 22:20 [30분 점검] 화로 world 실제 겹친 경우 `s57b`: e1 "in light above 4, doing smelt iron_ingot fuel birch_planks" Refuted 0/3(10분, 정당). 그런데 e2는 "옆에 dirt" — `s56b`에서는 같은 자리에서 "light + coal"로 묶었음: 묶기가 실행마다 달라짐. **프로그램이 묶게 함**: Refuted가 난 실험의 작업 명령(연료 birch_planks)과, 실패한 첫 에피소드가 같은 item에 썼던 다른 작업 명령(연료 coal)을 비교해, 아직 안 해 본 "그 조건 + 다른 방식의 작업"을 다음 가설로 정해 넘김(가설 단계는 그 실험을 쓰기만 함; `fp.paired`). 멈추고 tag `batch-1225-s58`로 다시 검(store `wk_s58b_sm`). dark_wear `s56`: e5(step 2450 save, 빛 1) 40분째.

- 12-25 22:50 [30분 점검] **죽은 실행**: dark_wear `s56` loop가 22:33에 FileNotFoundError로 죽음 — rollout 하나(e5_r3)가 환경 오류(MineRL socket)로 세 번 죽어 turn 기록이 없었고, 그 파일을 읽다 loop 전체가 멈춤. 고침(`episode_log.turns_of`: 파일이 없으면 빈 목록). tag `batch-1225-s59`로 같은 첫 에피소드에서 지금 코드(방법 바꾸기, 열린 쌍)로 다시 검(store `wk_s59_dw`). 화로 world 실제 겹친 경우 `s58b`: e1 "트인 바깥(can_see_sky 1)에서 birch_planks로 smelt"(up 6 + up 10) 30분째, 판정 전.

- 12-25 23:15 [30분 점검] 새 문제 없음. 화로 world 실제 겹친 경우 `s58b`: e1 "트인 바깥에서 birch_planks로 smelt" Unclear(42분: rollout 셋 모두 지하에 머묾), loop가 같은 가설의 다음 방법(up 16)을 돌리는 중. dark_wear `s59`: e1(새 pickaxe + up 16) Unclear 15분 → **같은 가설의 다음 방법이 저장 시점에서 시작**(step 1600, 빛 11: "same hypothesis, next way" + "starts from the earlier save"), e2 도는 중.

- 12-25 23:50 [30분 점검] 화로 world 실제 겹친 경우 `s58b`: "트인 바깥" 가설이 두 방법(up 6+10, up 16) 모두 Unclear(58분), "다른 방법" 요구 뒤 또 다른 후보("발밑이 dirt")로 감 — 목록에는 빛 15·can_see_sky 1이던 save(1400 step 전)가 있었음. 고침(프로그램): set-up이 두 번 성립하지 않았고 앞쪽 save 목록이 있으면 **같은 조건을 유지하고 목록의 save에서 시작하도록 요구**(`start_step`이 목록에 없으면 다시 물음, 3번까지; 다른 후보로 넘어가지 못함). `s58b` 멈추고 tag `batch-1225-s60`으로 다시 검(store `wk_s60b_sm`). dark_wear `s59`: e2(빛 11이던 save에서 시작) 35분째, 판정 전.

- 12-26 00:15 [30분 점검] 새 문제 없음, 판정 없음. 화로 world 실제 겹친 경우 `s60b`(23:48 시작): e1 "When the light level is above 0, doing smelt iron_ingot …"(발치의 coal ore를 캐 torch를 만들어 놓고 birch_planks로 smelt) 25분째. dark_wear `s59`: e2(빛 11이던 save에서 돌을 캠) set-up 쪽이 끝나고 반대쪽(어둠에서 캠) rollout 중, 65분째.

- 12-26 00:45 [30분 점검] **사용자 정정(12-26)**: "several rules"는 world에 숨은 rule이 여러 개라는 뜻이지 한 행동에 조건 둘이 아님 → 한 행동에 조건 둘인 경우는 본 실험을 막지 않는 별도 항목. **우리 방법 학습을 본 실험 방식으로 검**(tag `batch-1226-s61`, 00:44): `smelter`(GPU 4, store `wk_s61_sm`)와 `flint_age`(GPU 7, `wk_s61_fa`)에서 stone 5 + iron 2 train task를 순서대로, seed 0, 2×, `MM_KEEP_SAVES=1`. **dark_wear `s59`: 우리 방법이 빛 rule을 찾음** — "In light above 0 facing a gray stone block, doing keys attack … leads to gain cobblestone": 빛 11이던 save에서 시작한 쪽 2/3, 어둠 쪽 0/3(15턴), Supported; Generalized "Gaining cobblestone from stone blocks follows when an ambient light level greater than zero holds at the targeted block"; store `batches/1225-s59/run_data/memory/wk_s59_dw.json`; loop는 이어서 진행 중. `s60b`(화로 world seed 1): light 가설 e1 Unclear(49분), 다음 방법 중.

- 12-26 01:25 [30분 점검] 문제 하나 찾아 고침: dark_wear `s59`가 "light above 0"을 Supported로 저장한 뒤 **task를 이어 가지 않고** 같은 milestone(cobblestone 3)에 가설을 또 냄 — 이어 가기 조건이 "rollout 안에서 milestone이 채워짐"(3개)이었는데 rollout은 1~2개만 얻었음. 고침: Supported이고 item을 얻은 rollout이 있으면 거기서 새 지식을 들고 task를 이어 감(`experiment` 5., `best_rollout`). `s61` 중간 결과(옛 코드): smelter에서 stone_00 성공 1521 step, stone_02 성공 2325, stone_04 실패 1379 step(나무를 못 찾고 제자리에서 30턴 → `stall_turns` 종료; rule과 무관, loop도 "not a failure to learn from"). 세 world를 **같은 tag `batch-1226-s62`**로 다시 검: smelter(GPU 4, `wk_s62_sm`), flint_age(GPU 7, `wk_s62_fa`), dark_wear(GPU 6, `wk_s62_dw`), stone 5 + iron 2 train task, seed 0, 2×. `s61`·`s59`는 멈춤(결과 폴더 둠). `s60b`(GPU 5)는 그대로.

- 12-26 01:45 [30분 점검] `s62` 학습(우리 방법, 세 world) 도는 중, 새 문제 없음: smelter stone_00 성공 1461 step, stone_02 성공 3435; flint_age·dark_wear는 첫 task 중. **기록 기반 방법의 학습 단계도 같은 tag로 시작**(smelter, 같은 7 task, seed 0, 2×): MineEvolve(GPU 5, store `me_s62_sm`), Optimus-1 memory(GPU 7, `o1m_s62_sm`) — 새 world에서 동작하는지 확인을 겸함. `s60b`(한 행동에 조건 둘, 별도 항목): light 가설 Unclear 다섯 번째, 그대로 둠.

- 12-26 01:56 [사용자 지시] 기록 기반 방법은 더 건드리지 않으니 일부 task가 아니라 **전체 train task에서 돌려 memory를 뽑아 둠**. 7-task로 걸었던 MineEvolve·Optimus-1 memory(smelter) 두 실행을 멈추고(내가 건 것, session id로), 같은 tag `batch-1226-s62`에서 **세 world × 두 방법 = 6개 실행**을 전체 35 train task(wooden 5, stone 5, iron 8, gold 3, redstone 3, diamond 4, armor 7)로 검(01:56): store `me_b62_{sm,fa,dw}`, `o1m_b62_{sm,fa,dw}`, seed 0, 2×, GPU 4~7에 나눔, 로그 `run_data/logs/learn_b62_*.log`. WALL-E 2.0은 코드가 없어 아직 못 돎. 우리 방법 학습 3개(`s62`)는 그대로 도는 중.

- 12-26 02:05 [방법 개선: 구조] **가설(무엇을 시험할지)과 set-up 계획(어떻게 만들지)을 두 단계로 나눔**(`designer/setup_plan.py`, `loop.setup_plan: true`): 가설은 판정이 날 때까지 그대로; set-up 계획은 별도 호출이 가능한 방법을 모두 내고 프로그램이 종류 순으로 정렬 — ① 조건이 이미 성립해 있던 save ② 다시 시작 지점에서 가진 것으로 ③ 필요한 것을 들고 있던 save ④ 가진 것으로 만들어서 ⑤ 찾아감. 실험이 아무것도 시험하지 못하면 loop가 다음 방법으로 내려가고, 다 쓰면 그 조건은 열린 채 다음 후보로. 12-25 저녁에 덧댄 것들(명령 금지, save 요구)은 이 설정에서 꺼짐. 시험: tag `batch-1226-s63`, 끝난 첫 에피소드 둘에서 loop만 — 작은 방(`s43` 에피소드, store `wk_s63_mx`)과 화로 world seed 1(store `wk_s63b_sm`; 옛 코드의 `s60b`는 멈춤).

- 12-26 02:15 [30분 점검] 새 문제 없음. **우선순위(사용자, 12-26): 우리 방법 개선이 항상 맨 앞**; 기록 기반 방법 실행·WALL-E 2.0은 빈 시간에(메모리 `method-improvement-first`). 구조 정리 시험 `s63`(set-up 계획 단계): 02:12에 loop 둘 시작, 화로 world seed 1은 failure point iron_ingot까지, 아직 계획 출력 전. 우리 방법 학습 `s62`: smelter 돌 task 2 성공 후 셋째 중; flint_age·dark_wear는 첫 돌 task가 world의 rule에 막혀 진행 중(flint_age: 12,000 step째 맨손으로 log를 못 얻음 — rule대로). 기록 기반 방법 `b62`(전체 35 task): 끝난 에피소드 MineEvolve sm 4 / dw 3 / fa 0, Optimus-1 memory sm 3 / dw 5 / fa 0, 끝난 것은 모두 wooden 단계 성공; flint_age는 첫 task에서 rule에 막혀 있음.

- 12-26 02:50 [30분 점검] **방법 개선**: (a) set-up 계획 단계 수정 둘(작업 명령은 가설이 쓴 그대로; 모든 새 가설에 대해 실행), (b) **각각 Refuted된 조건 둘 이상은 다음 실험에서 함께 만든다**(프로그램이 정함, `loop.together`). 시험 `batch-1226-s64`: 작은 방 — "In light above 0, doing smelt iron_ingot leads to gain iron_ingot" 3/3 vs 0/3 Supported, 11분, task도 성공, Generalized 저장. 화로 world seed 1 — 첫 가설이 light; set-up 계획 "save_holds@14607 / search"; e1은 그 save 자리에서 화로 놓을 자리가 없어 NOT TESTED → 다음 방법(up 5)으로 e2 중. `s62` 우리 방법 학습: smelter 돌 5개 끝(4 성공, stone_04는 나무 못 찾음 → 배울 실패 아님), iron task로 넘어감; flint_age stone_00 실패 14,400 step → loop, failure point wooden_pickaxe, e1이 "light ≥ 12 → stick"(기록의 우연한 차이, stick은 이미 9개 보유) — 판정 지켜봄; dark_wear stone_00 실패 14,400 → loop, failure point stone_shovel. `b62` 기록 기반 방법: sm 7/7, dw 6/6(dark_wear stone_00도 성공), fa 1개 끝(실패) — 오류 없음.

- 12-26 03:15 [30분 점검] 실행 오류 없음, 비용 `s62`+`b62` 합계 $13.05. 우리 방법 학습 `s62`: smelter는 iron_00 첫 에피소드 중(02:31~); flint_age e1("light ≥ 12 → stick") 34분째; dark_wear stone_00의 실패는 rule 이전의 것 — T24에 cobblestone 1을 얻고 구덩이 안에서 craft가 "no room to put the crafting_table down", 이어 `up 4`가 그 cobblestone을 발판으로 써 버림; loop e1은 "cobblestone을 들고 앞이 비어 있으면 craft stone_shovel"을 그 직전 save(1879)에서 시험 중. 구조 정리 시험 `s64b`(화로 world seed 1, 별도 항목): light 가설의 두 방법 모두 NOT TESTED(save 자리에 화로 놓을 곳 없음; up 5는 2칸에서 막힘) → 계획한 방법을 다 써서 다음 후보(height)로 넘어감 — set-up 계획이 방법을 둘만 냄(torch를 만드는 길 없음: 석탄 미보유). `b62`: sm 7/7, dw 6/6, fa 1개 끝(실패), 진행 중.

- 12-26 03:45 [30분 점검] **방법 개선(사용자 지적: 프롬프트가 후보를 좁게 한정)**: 후보의 종류를 한정하지 않음 — (a) 같은 작업 + 조건, (b) 그 item을 얻는 다른 작업, (c) 그 item의 목적에 이르는 다른 길; `<differences>`의 첫 차이를 반드시 넣으라는 강제와 "차이가 보인 다른 item에 대한 가설" 강제를 뺌(이미 충분히 가진 item은 제외). **failure point = 한 번도 못 얻은 첫 milestone**(다음 milestone을 얻었으면 지난 것으로)으로 고침: flint_age 에피소드에서 wooden_pickaxe → log. tag `batch-1226-s65`, flint_age 끝난 첫 에피소드에서 loop만(`wk_s65_fa`, GPU 7): failure point log 1, e1 "With hand air facing a dark oak log, doing attack …"(손에 든 것을 바꿈) 도는 중. 옛 코드의 flint_age 학습(`s62_fa`)과 `s64b`는 멈춤. `s62` dark_wear stone_00: "cobblestone을 들고 앞이 비어 있으면 craft stone_shovel" 3/3 Supported, task 성공, $5.97, store `wk_s62_dw`에 저장 → 다음 task로. `s62` smelter: **iron_00이 기억 없이 성공(12,604 step)** — 이 seed에서는 rule에 안 걸림, loop 없음 → iron_02로. `b62`: sm 7/7, dw me 6/6·o1m 6/7, fa 1/3씩. 오류 없음.

- 12-26 04:25 [30분 점검] 오류 없음. **방법 개선: 성공한 에피소드에서도 배움**(`ours_loop.py --hard-won`, phase1은 `MM_LEARN_FROM_SUCCESS=1`일 때): 같은 작업이 `loop.hard_won_min`(2)번 이상 결과 없이 끝난 뒤에 그 item이 들어온 step이 있으면, 에피소드를 그 gain 직전까지만 읽어 failure point로 삼고 gain은 비교 대상이 됨. 계기: `s62` smelter iron_00이 지하에서 smelt 2번 실패 후 지상에서 성공(12,604 step) — task 성공이라 loop가 안 돌았음. 시험: tag `batch-1226-s66`, 그 에피소드에서 loop만(`wk_s66_sm`, GPU 5). `s65` flint_age loop: e1("빈손으로 log") 45분째 진행. `s62`: smelter iron_02 중, dark_wear stone_02 중. `b62`: me sm 7/8·dw 6/7·fa 1/3, o1m sm 7/7·dw 7/9·fa 1/4.

- 12-26 04:45 [30분 점검] 오류 없음. **성공한 에피소드에서 배우기 시험 통과**(`s66`, smelter iron_00 성공 에피소드): "iron_ingot was worked for 2 times without gain before it came" → failure point iron_ingot → e1 "a torch is placed … at the furnace → smelt gives iron_ingot" 2/3 vs 0/3(15턴) Supported, 23분; Generalized "Smelting an item in a furnace follows when sufficient illumination holds directly at the furnace location"; store `batches/1226-s66/run_data/memory/wk_s66_sm.json`. `s65` flint_age: e1("빈손으로 log") rollout 3개 끝, 판정 읽는 중. → 우리 방법 학습을 새 코드로 다시 검: tag `batch-1226-s67`, 세 world, 같은 7 task, seed 0, `MM_LEARN_FROM_SUCCESS=1`(store `wk_s67_{sm,fa,dw}`); 옛 코드의 `s62` 우리 방법 실행 둘(sm, dw)은 멈춤(결과 둠). `b62`: me sm 9/10·dw 6/7·fa 1/4, o1m sm 7/7·dw 8/10·fa 1/5.

- 12-26 05:20 [30분 점검] 문제 둘 찾아 고침(`s65` flint_age loop에서): (1) e1 "빈손으로 dark oak log를 침"의 rollout 3개가 실제로 시험을 했는데(빈손, log를 여러 턴 침, gain 없음) set-up 점검이 "dark oak log not brought about"로 읽어 NOT TESTED → set-up 점검은 작업 대상을 가리키는 부분을 묻지 않고 실험이 바꾼 것만 봄(`judge.SETUP_HELD`); (2) 그 rollout들이 6000 step window를 끝까지 돌아 실험 하나에 77분 → 명령이 item을 이름하지 않는 작업도 occurrence 뒤 `stop_after_worked_turns`(8)턴 동안 item이 없으면 끝냄. 세 world 학습을 tag `batch-1226-s68`로 다시 검(같은 7 task, seed 0, `MM_LEARN_FROM_SUCCESS=1`, store `wk_s68_{sm,fa,dw}`); `s67` 셋과 `s65`는 멈춤(결과 둠; `s67`은 sm·dw 돌 task 1개씩 성공, 배울 단계 없음까지). `b62`: me sm 9/10·dw 6/7·fa 1/4, o1m sm 9/10·dw 8/10·fa 1/5, 오류 없음.

- 12-26 05:45 [30분 점검] 오류 없음. `s68` 우리 방법 학습: smelter stone_00 성공(배울 단계 없음), stone_02 성공 4324 step → 성공한 에피소드에서 배우기가 stone_axe에서 열림(craft가 "no room to put the crafting_table down", "missing material"로 2번 실패 뒤 성공) — 메시지가 원인을 말하는 실패라 실험할 것이 아님 → **고침(다음 batch부터): 메시지가 원인을 이름하는 실패(`dom.explained`)는 세지 않음**; 지금 실행은 그대로 둠(긴 실행은 무의미해지는 문제가 아니면 다시 걸지 않음). flint_age·dark_wear는 첫 task 중. `b62`: me sm 9/10·dw 6/7·fa 1/5, o1m sm 9/10·dw 8/10·fa 1/6; sm·dw는 iron_00 중.

- 12-26 06:15 [30분 점검] 오류 없음. `s68` 우리 방법 학습 — smelter: 돌 task 4개 끝(stone_00·02·06 성공, stone_04는 나무 못 찾음 960 step → 배울 실패 아님), stone_02의 성공 에피소드에서 "앞 칸이 비어 있으면 craft stone_axe" 3/3 Supported(15분, $1.50) + Generalized "Crafting a tool follows when an unobstructed, open block space holds directly in front of the agent at foot level" 저장(`wk_s68_sm`); stone_08 중, 그 뒤 iron 2개. flint_age·dark_wear: 첫 task(05:16~) 아직 중. `b62`: **Optimus-1 memory가 smelter iron_00에서 24,000 step 실패**($2.78); me sm 9/10(iron_00 중)·dw 6/8·fa 1/5, o1m sm 9/11·dw 8/10·fa 1/6.

- 12-26 06:45 [30분 점검] 오류 없음. `s68` 우리 방법 학습 — smelter: 돌 5개 끝, **iron_00이 기억 없이 6,826 step에 성공**(smelt가 한 번에 됨 — rule에 안 걸림); 성공 에피소드에서 배우기는 stone_pickaxe의 craft 실패 2번에서 열림(이 batch는 `dom.explained` 수정 전). flint_age: stone_00 실패 14,400 → failure point log; e1 "빈손으로 log" **Refuted 0/3, 9분**(05:15의 두 수정이 동작: 시험으로 세어짐, 일찍 끝남); e2 "In hand dirt, … attack on dark oak log"(실패한 에피소드와 같은 조건 — 지켜봄). dark_wear: stone_00 실패 14,400 → failure point cobblestone 1(restart 11,200), 가설 전. `b62`: me sm 9/11·dw 6/8·fa 1/6, o1m sm 9/11·dw 8/10·fa 1/7; o1m dw iron_00 2시간째.

- 12-26 07:20 [30분 점검] **문제 찾아 고침: 수치 조건이 약한 값에서 Refuted** — `s68` dark_wear e1 "In an area with light above 2, mining a gray stone block … leads to gain cobblestone"가 light 3이던 save(10405)에서 시험되어 0/3 Refuted(rule은 light 10 이상). 고침(`hypothesis.STEPS` "Graded conditions", `setup_plan`): 조건이 양(밝기, 높이, 닳은 정도, 개수)이면 닿을 수 있는 가장 강한 값에서 시험하고 그 값을 situation에 씀; 약한 값에서의 Refuted는 더 강한 값에 대해 아무것도 말하지 않음(조건은 열린 채). 짧은 시험: tag `batch-1226-s69`, `s68` dark_wear 첫 에피소드에서 loop만(`wk_s69_dw`, GPU 5). 긴 실행 `s68`은 그대로. 그 밖: flint_age e1 "빈손" Refuted 9분, e2 "흙을 들고" Refuted, e3·e4 "빈손 + 옆에 흙을 놓음"(함께 시험하기가 발동했으나 근거 없는 조합) — 이 에피소드 기록에는 flint/gravel이 없어 길이 안 보임; smelter iron_00 성공 에피소드에서는 stone_pickaxe craft 실패(메시지가 원인을 말함)에 실험 3개째(이 batch는 수정 전). `b62`: me sm 9/11·dw 6/8·fa 1/6, o1m sm 9/11·dw 8/11·fa 1/8.

- 12-26 07:45 [30분 점검] 오류 없음. 짧은 시험 `s69`(dark_wear, 수치 조건 수정): 첫 가설이 "In light at least 10, attacking a gray stone block with a wooden pickaxe leads to gain cobblestone"(전: "light above 2"), set-up 계획 "search", e1 진행 중(07:24~). **고침: 함께 시험하기는 근거가 있던 조건만, 같은 묶음은 한 번만**(가설 JSON에 `ground` 추가) — `s68` flint_age에서 근거 없는 조합("빈손/흙을 들고 + 옆에 흙")이 e3~e6으로 되풀이됨. `s68` 상태: smelter는 iron_00 성공 에피소드의 stone_pickaxe craft 실패에 실험 4개째(수정 전 코드), dark_wear는 light가 약한 값에서 Refuted된 뒤 e2 "hand_damage at most 3", flint_age는 위와 같음 → 세 실행 모두 고친 문제에 걸려 있어 `s69` 결과를 보고 한 번에 다시 검. `b62`: me sm 10/12·dw 7/10·fa 1/6, o1m sm 9/11·dw 8/11·fa 1/8.

- 12-26 08:25 [30분 점검] GPU 4~7이 사용률 98%, 메모리 거의 참(GPU 6: 97/98 GB; 내 실행 10개 + 다른 사용자) → 실험이 느려지고 MineRL crash가 남. **우리 방법 `s68` 학습 셋을 멈춤**(셋 다 이미 고친 문제에 걸려 무의미: dark_wear는 light가 약한 값에서 Refuted, flint_age는 근거 없는 조합 반복 e8까지, smelter는 설명되는 craft 실패에 e4). 짧은 시험 `s69`(dark_wear): 가설 "light at least 10"은 옳았으나 set-up이 `up 8`(어두운 곳의 stone이 안 부서져 0칸) → 49분에 시험 못 함; light 12에 wooden_pickaxe를 든 save(1080)가 목록에 있었는데 "stone을 그 뒤 한참 뒤에야 침"이라 계획이 건너뜀 → **고침: 조건이 성립하던 save에서 시작해 거기서 대상을 찾아가는 방법(`save_then_thing`)을 따로 둠**; placeholder 문구 버그도 고침. 다시 시험: tag `batch-1226-s70`, 같은 에피소드에서 loop만(`wk_s70_dw`, GPU 6). 세 world 학습은 이 시험이 통과하면 한 번에 다시 검. `b62` 계속: me sm 10/12·dw 7/10·fa 1/7, o1m sm 9/12·dw 8/11·fa 1/9.

- 12-26 08:45 [30분 점검] **짧은 시험 `s70` 통과(dark_wear)**: set-up 계획 "save_then_thing@1080 / search" → light 12에 wooden_pickaxe를 든 save에서 시작; e1 "In light at least 11, mining a gray stone block with a wooden pickaxe leads to gain cobblestone" 3/3(다른 쪽은 실패한 에피소드의 56턴) Supported, 20분, task도 성공; Generalized "Cobblestone is gained follows when an ambient light level of at least 11 holds in the player's immediate surroundings"; store `batches/1226-s70/run_data/memory/wk_s70_dw.json`. 사용자 말(가설에 맞는 시점으로 돌아가기)은 제안이었음 → 넣은 코드(`loop.saves_by_condition`)는 꺼 둠, 필요가 보이면 켬. **세 world 학습을 다시 검**: tag `batch-1226-s71`(오늘의 수정 전부), 같은 7 task, seed 0, `MM_LEARN_FROM_SUCCESS=1`, store `wk_s71_{sm,fa,dw}`. `b62`: me sm 10/12·dw 7/11·fa 1/7, o1m sm 10/13·dw 8/11·fa 1/9, 오류 없음. GPU 4~7 사용률 98~99%.

- 12-26 09:15 [30분 점검] 오류 없음, 다시 건 것 없음. `s71` 우리 방법 학습: smelter stone_00·02 성공(배울 단계 없음), stone_04 중; dark_wear stone_00 성공 2017 step(이번엔 지표의 밝은 stone — rule에 안 걸림), stone_02 중; flint_age stone_00 첫 에피소드 중. 저장된 지식 아직 없음. `b62`: me sm 10/13·dw 7/11·fa 1/7, o1m sm 10/13·dw 8/12·fa 1/10. 빈 시간 작업: WALL-E 2.0 구현 범위 조사(agent).

- 12-26 09:45 [30분 점검] 오류 없음, 다시 건 것 없음. GPU 4~7 포화로 느림: `s71` 우리 방법은 30분 동안 끝난 에피소드 없음(smelter stone_04 09:01~, dark_wear stone_02 08:55~, flint_age stone_00 08:45~). `b62`: me sm 10/13·dw 7/11·fa 1/8, o1m sm 10/13·dw 8/12·fa 1/10. WALL-E 2.0 조사 끝: Mars(2D Crafter 계열)용 agent 코드는 공개 저장소에 없음(ALFWorld용만) → 논문과 공개 프롬프트를 따라 구현(MineEvolve와 같은 방식); 정한 것 — 성공/실패는 "명령이 노린 item이 들어왔는가", rule이 쓰는 state는 다른 행과 같은 state 줄(height, light, can_see_sky, 손, inventory). 구현은 빈 시간 작업으로 agent에 맡김(commit은 내가 검토 후).

- 12-26 10:15 [30분 점검] 오류 없음, 다시 건 것 없음, 모두 살아 있으나 느림(load 46, GPU 포화). `s71` 우리 방법: flint_age stone_00 실패 14,400 → failure point log 1, e1 "빈손으로 dark oak log" 시작; smelter stone_04는 나무를 찾아 둘러보는 중(692턴, 9,150 step); dark_wear stone_02는 13,000 step째(y 48의 구덩이). 저장된 지식 아직 없음. **WALL-E 2.0 구현 반영**(commit, `memory/walle2_memory.py`, 오프라인 시험 통과; 논문을 따라 작성, knowledge/scene graph 없음) → 짧은 시험 `batch-1226-w2a`: smelter stone_00 + iron_00 학습(GPU 7, store `walle2_w2a_sm`), 22분에 28턴(턴마다 예측 호출이 더해져 느림). `b62`: 30분 동안 끝난 것 없음(여섯 실행 모두 긴 iron/stone task 중).

- 12-26 10:25 [사용자 승인] 서버 부하를 덜려고 **flint_age의 기록 기반 방법 두 실행(`me_b62_fa`, `o1m_b62_fa`)을 잠시 멈춤**(MineEvolve 8개, Optimus-1 memory 10개 에피소드까지 끝남; 결과·store 그대로). 다시 걸 때: `batches/1226-s62`에서 같은 명령(`--method mineevolve --store b62_fa --world cw_flint_age --plan`, `--method optimus1_memory --o1m b62_fa …`) — 끝난 에피소드는 건너뜀.

- 12-26 10:30 [확인 필요, 내 실수] `b62`에서 MineEvolve와 Optimus-1 memory에 **같은 store 이름**(`b62_sm`/`b62_fa`/`b62_dw`)을 줌 → 두 방법이 `run_data/state/phase1_<store>.json`(measures, ledger)과 `logs/phase1_<store>/<order>.log`를 함께 씀(서로 덮어씀). 에피소드 결과(`results/<condition>/…`)와 memory store(`me_*.json`, `o1m_*/`)는 condition별로 따로라 온전함. 영향: 그 state 파일의 집계·ledger는 믿을 수 없음(집계는 results에서 다시 셈), phase2의 `--cut N`(중간 snapshot)은 이 실행들에 쓰지 않음. 앞으로 방법마다 store 이름을 다르게 줌.

- 12-26 10:50 [30분 점검] 부하 조금 내림(load 41). `s71` 우리 방법: dark_wear stone_02 실패 14,400 → failure point cobblestone 3, set-up 계획 "save_then_thing@1824 / @2019 / @2224 / search"(light 12이던 save들), e1 진행 중; smelter stone_04는 12,015 step에 실패(나무 못 찾음, 배울 실패 아님, $3.85) → stone_06; flint_age는 e1 "빈손" 뒤 e2 "옆에 poppy를 놓음" Refuted, e3 그 둘을 함께(근거 없는 조합이 또 나옴 — 가설이 스스로 ground를 적어 내 거름이 안 됨). **WALL-E 2.0 짧은 시험 `w2a`에서 문제**: world model(LLM)이 명령의 뜻을 몰라 `craft wooden_pickaxe`를 "작업대를 먼저 놓아야 함"으로 66턴 중 39번 막음(craft 명령은 작업대를 스스로 놓음) → world model과 rule 추출 프롬프트에 agent가 받는 명령 설명을 넣음; `w2a` 멈추고 `batch-1226-w2b`로 다시(GPU 6, store `walle2_w2b_sm`). `b62`(sm·dw 네 실행): 30분 동안 끝난 것 없음, 긴 iron task 중.

- 12-26 11:15 [30분 점검] 오류 없음, 다시 건 것 없음. `s71` 우리 방법: **smelter가 iron_00에 들어감**(10:54~; 돌 task 5개 중 4 성공, 배울 단계 없음); dark_wear stone_02의 e1(light 12 save에서 시작) 39분째 진행; flint_age e5까지(근거 없는 조합 반복: poppy, 빈손, stick). WALL-E 2.0 `w2b`: stone_00 성공 2036 step, $0.83(다른 방법 ~$0.15), 41턴 중 14턴에서 예측 모델이 막음(수정 전 66턴 중 39), rule 0개(정확 9, 틀린 예측 7) → iron_00 중. `b62`: me sm 10/14·dw 7/11(iron_02 21,000 step째), o1m sm 10/14·dw 8/13.

- 12-26 11:45 [30분 점검] 오류 없음, 다시 건 것 없음. `s71` 우리 방법: dark_wear stone_02의 e1(light 12 save에서) rollout 3개 끝나고 판정 읽는 중(70분 걸림: r2는 crash 뒤 재시도, 7,824 step); smelter iron_00 첫 에피소드 49분째; flint_age e7(근거 없는 조합 계속, "together: 4 conditions"). WALL-E 2.0 `w2b` iron_00 31분째. `b62`: 30분 동안 끝난 것 없음(me sm 10/14·dw 7/11, o1m sm 10/14·dw 8/13).

- 12-26 12:20 [30분 점검] **문제 찾아 고침: 준비가 성립했는지를 글로 판단해 옳은 조건이 또 Refuted** — `s71` dark_wear stone_02 e1 "at a stone block clearly visible under ambient light in an underground tunnel …"(값 없음)이 light 12 save에서 시작했으나 rollout이 어두운 지하로 내려가 돌을 쳤고, 점검이 "set-up holding"으로 읽어 0/3 Refuted; e2는 "biome_temperature at most 0.8". 고침: state field가 조건을 담으면 (field, side, value)를 정하고(`setup_plan.reads`, 값이 없으면 set-up이 닿는 값), **작업 턴마다 그 field를 프로그램이 읽어** 성립 여부를 정함(`Loop._held`); 아니면 전처럼 글로 판단. 짧은 시험: tag `batch-1226-s72`, 그 에피소드에서 loop만(`wk_s72_dw`, GPU 6). `s71` 그 밖: smelter iron_00 첫 에피소드 80분째; flint_age e8 "birch log를 침"(다른 대상 — 넓힌 프롬프트의 (b) 종류). WALL-E 2.0 `w2b` iron_00 60분째. `b62`: me sm 10/15·dw 7/12, o1m sm 10/14·dw 8/13.

- 12-26 12:45 [30분 점검] 오류 없음. 짧은 시험 `s72`(dark_wear, 프로그램이 조건 성립을 읽음): 가설 "In light at least 12 at a stone block …", e1 — cobblestone 1/3, 나머지 둘은 어두운 곳에서 친 것이라 시험으로 세지 않음 → **Unclear(NOT TESTED), Refuted로 잘못 적히지 않음**, 같은 가설의 다음 방법(save 1824에서 옆의 흙을 파 가까운 돌을 드러냄)으로 e2 중. **`s71` smelter가 rule에 걸림**: iron_00 실패 24,076 step → failure point iron_ingot; 에피소드는 planks 12번·log 3번으로 smelt(밝은 곳 포함) 모두 실패, coal은 안 씀 → e1 "fuel coal"(ground: 그 기록 + 작업 자리에 coal ore가 보임) — 어두운 지하에서 coal로 smelt 0/3 Refuted(불빛 rule도 걸림: **조건 둘이 실제 task에서 겹친 경우**); 이어 "open pair"가 planks로 다시(원래 실패한 작업 — 낭비), e2 중. flint_age e8 "birch log". WALL-E `w2b` iron_00 90분째. `b62`: me sm 10/15·dw 7/12, o1m sm 10/15·dw 8/13.

- 12-26 13:15 [30분 점검] 오류 없음, 다시 건 것 없음. **`s71` smelter iron_00: e4가 비어 있던 조합으로 감** — e1 coal(어두운 곳) Refuted, e2 planks·e3 oak_log("open pair", 원래 실패한 작업의 반복 — 낭비 2번, 14분) Refuted, e4 "inventory holds coal and light is at least 11 → smelt … fuel coal": r2는 task 성공(7,624 step), r3 실패, r1은 crash 뒤 재시도 중. 짧은 시험 `s72`(dark_wear): e1 1/3·e2 0/3 모두 Unclear(NOT TESTED — 밝은 곳에서 돌을 친 rollout이 2개가 안 됨; 틀림으로 적히지 않음), e3 마지막 방법(지상으로 올라가 light 15에서) 중. `s71` flint_age e8 "birch log" Refuted → "together: 5 conditions". dark_wear e2 "biome_temperature"(77분째). WALL-E `w2b` iron_00 2시간째. `b62`: 30분 동안 끝난 것 없음.

- 12-26 13:50 [30분 점검] **`s71` smelter iron_00: 조건 둘이 겹친 rule을 실제 task에서 찾아 저장** — e1 coal(어두운 곳) Refuted, e2 planks, e3 oak_log Refuted, e4 "inventory holds coal and light is at least 11 → smelt … fuel coal" Unclear 1/3, e5 같은 가설 **Supported: 2/3 대 0/3**(다른 쪽: light ≤2에서 coal), task도 rollout에서 성공; Generalized "Smelting a refined metal ingot follows when high-temperature concentrated fuel is burned under an ambient illumination level of at least 11 at the smelting site"; loop 19 에피소드, 76,148 step, $7.02, 79분 → iron_02로. **멈춤(내가 건 것, 결과 보존)**: `s71` flint_age(log 1에서 가설 10개 모두 Refuted, $14.48; 다음 task도 같은 자리에서 같은 값을 쓸 것 — 방법이 이 world의 첫 rule을 못 찾는 동안 돌리지 않음), `s71` dark_wear(옛 코드라 store에 빛 가설이 Refuted로 잘못 들어감; "together"로 빛+biome_temperature 중이었음). 짧은 시험 `s72`(dark_wear): 세 방법 모두 NOT TESTED(agent가 어두운 곳으로 가서 침; "light was 4, not at least 12") → e4 "height at least 64". 고침: 프로그램이 읽는 조건을 rollout에게도 "작업하는 턴에 state line의 그 field가 이 값이어야 한다"로 줌. WALL-E `w2b` iron_00 3시간째(220턴, 17,500 step). `b62`: me sm 10/15·dw 7/13, o1m sm 10/15·dw 8/14.

- 12-26 14:20 [30분 점검] 오류 없음. WALL-E 2.0 짧은 시험 `w2b` 끝: smelter stone_00 성공 2,036 step, iron_00 성공 20,528 step($5.03; 제련 11번 실패 뒤 성공), 228턴 중 30턴 막음(대부분 keys 명령), rule 1개 뽑힘("For action smelt, if is_raining is True, the action will fail") → 실제 기록과 어긋나 prune됨, 남은 rule 0 — 장치는 의도대로 동작. **전체 35 train task로 걸음**: `w2f_sm`(GPU 6, `batch-1226-w2b`), `w2f_dw`(GPU 7; 첫 시도는 그 묶음에 dark_wear world가 없어 바로 죽음 → 같은 WALL-E 코드의 `batch-1226-w2c`에서 다시 검), store 이름은 다른 방법과 겹치지 않음. 짧은 시험 `s73`(dark_wear, rollout에게 조건을 줌): 이번엔 가설이 "발밑 돌의 윗면을 침"으로 나와(빛이 아님) 본 것을 시험하지 못함, e1 Unclear, e2 중. `s71` smelter iron_02 40분째. `b62`: me sm 10/16·dw 7/13, o1m sm 11/16·dw 8/14.

- 12-26 14:50 [30분 점검] 오류 없음. WALL-E 2.0 전체: `w2f_sm` 2/2 성공(wooden), `w2f_dw` 4/4 성공(wooden). `s71` smelter iron_02 70분째. `b62`: 30분 동안 끝난 것 없음. 짧은 시험 `s73`(dark_wear): e1·e2 "발밑 돌의 윗면" Unclear, Refuted → e3 "height at least 53"(프로그램이 height를 읽음) 중 — 높이와 빛이 같이 움직이는 경우(지상 가까이 = 밝음)라 판정을 볼 것. **방법 변경**: `<tried>` 표에 이 failure point에서 돈 실험들의 rollout(작업 방식 × 그 턴의 값, 얻음/못 얻음)을 넣고, 가설 단계가 표에 없는 조합을 먼저, 근거가 가장 많은 후보를 먼저 고르게 함; 프로그램이 정하던 "together"와 "open pair"는 끔(`hyperparams_q25.yaml`). 시험: tag `batch-1226-s74`, `s71`의 smelter iron_00 실패 에피소드에서 loop만(`wk_s74_sm`) — 기준: coal(어두운 곳) 뒤 planks/log 재시험 없이 "coal + 밝은 곳"으로 가는가.

- 12-26 15:15 [30분 점검] 오류 없음, 다시 건 것 없음. 짧은 시험 둘 다 아직 결론 없음: `s74`(smelter, 해 본 조합의 표) e1 "coal" Unclear(NOT TESTED: rollout이 coal로 smelt하는 데까지 못 감) → e2 같은 가설 다시; `s73`(dark_wear) e3 "height at least 53" Refuted 0/3(틀린 원인이 rule로 적히지 않음) → e4 "height + 윗면"(빛으로 가지 않음). `s71` smelter iron_02 100분째(진행 중). WALL-E 2.0: `w2f_sm` 5/5, `w2f_dw` 5/5(wooden 끝, stone 시작). `b62`: me sm 10/17·dw 7/13, o1m sm 11/16·dw 8/14.

- 12-26 15:50 [30분 점검] **죽은 실행 찾음**: 짧은 시험 `s74`(GPU 6)의 e1·e2 rollout 18번이 모두 `CUDA out of memory`로 죽음(GPU 6 메모리 88/98 GiB — 다른 사용자 + 내 `w2f_sm`); loop는 이를 "NOT TESTED"로 세고 넘어가 e3 "fuel wooden_pickaxe"까지 감 → 시험으로 쓸 수 없음, 멈춤(결과 보존). `s73`(dark_wear, GPU 5)은 e4 "height + 윗면"으로 빛에 가지 않아 멈추고 그 자리(GPU 5, 18 GiB 여유)에 `s74b`로 같은 시험을 다시 검(`wk_s74b_sm`). 남길 것: rollout이 모두 crash하면 가설을 넘기지 말고 loop가 멈춰 알려야 함. `s71` smelter iron_02 130분째. WALL-E 2.0: `w2f_sm` 6/6, `w2f_dw` 6/6. `b62`: me sm 10/17·dw 7/14, o1m sm 11/16·dw 8/14.

- 12-26 16:15 [30분 점검] **짧은 시험 `s74b`(smelter, 해 본 조합의 표; GPU 5) 의도대로**: e1 "coal"(어두운 곳) Refuted 0/3 → e2 곧바로 "light at least 11 and the inventory holds coal …"(프로그램이 light ≥11을 읽음) — planks·log 재시험 없음; e2 판정 대기(crash 7번은 재시도로 넘어감). `s71` smelter **iron_02 실패 24,000 step($5.24)**: rule 때문이 아님 — 812턴 중 806턴이 keys, andesite 지대에서 cobblestone을 못 구함(1.16.5에서 andesite는 돌 도구 재료가 아님; 실제 게임 그대로) → 제련까지 못 가 저장한 rule을 쓸 기회가 없었음; loop 시작(cobblestone에서 가설을 낼 것 — 지켜봄). WALL-E 2.0: `w2f_sm` 6/6, `w2f_dw` 6/6(stone_02 50분째). `b62`: me sm 10/18·dw 7/14, o1m sm 11/16·dw 8/15.

- 12-26 16:45 [30분 점검] 오류 없음, 다시 건 것 없음. 짧은 시험 `s74b`(smelter): e2 "light at least 11 + coal"의 rollout **3개 모두 task 성공**(4,883 / 4,915 / 4,935 step), 다른 쪽(조건 없이) 도는 중 — 판정 대기; OOM crash 12번은 재시도로 넘어감. `s71` smelter iron_02(andesite 지대에서 실패): failure point cobblestone 3, 가설을 내는 데 25분, set-up 계획 "save_holds@19415 / held", e1 "dirt를 갖고 up 3을 하면 cobblestone을 얻는다"(근거 약함 — 지켜봄). WALL-E 2.0: 두 world 모두 stone_02에서 80분째(sm 60턴 2,363 step, dw 116턴 6,822 step; 턴마다 예측과 다시 묻기로 느림, 죽지 않음). `b62`: me sm 10/18·dw 7/14, o1m sm 11/17·dw 8/15. GPU 4–7 메모리 89–92/98 GiB.

- 12-26 17:15 [30분 점검] 오류 없음, 다시 건 것 없음, 30분 동안 끝난 에피소드 없음. 짧은 시험 `s74b`: e2의 다른 쪽 rollout 3개가 47분째 도는 중(6,500–8,200 step; 살아 있음), 판정 대기. `s71` smelter iron_02의 loop: e1 "dirt를 갖고 up 3" Refuted 0/2(33분). WALL-E 2.0: 두 world 모두 stone_02에서 110분째. `b62`: 변화 없음(me sm 10/18·dw 7/14, o1m sm 11/17·dw 8/15).

- 12-26 17:50 [30분 점검] **짧은 시험 `s74b` 통과**(smelter iron_00의 실패 에피소드, 해 본 조합의 표 + rollout에게 조건을 줌): e1 "coal" Refuted → e2 "light at least 11 + coal" **Supported 3/3 대 0/3**, Generalized "Gaining a refined metal ingot follows when high-density mineral fuel is supplied under an ambient light level of at least 11…"; 실험 2번(오전 5번), store `batches/1226-s74/run_data/memory/wk_s74b_sm.json`. **죽은 실행**: `s71` smelter(옛 코드, GPU 7) iron_02 loop의 e2 rollout 3개가 모두 3번씩 crash(GPU 메모리)하고 "결과 없음"으로 세어짐 → 멈춤. GPU 자리를 위해 WALL-E 2.0 `w2f_sm`·`w2f_dw`도 멈춤(둘 다 stone_02에서 140분째였음; 끝난 6개씩은 남고 이어 돌릴 수 있음). **새 코드로 다시 검**: tag `batch-1226-s75`, 우리 방법 7 task — smelter(`wk_s75_sm`, GPU 7), dark_wear(`wk_s75_dw`, GPU 6). `b62`: me sm 10/18·dw 7/15, o1m sm 12/18·dw 8/15.

- 12-26 18:15 [30분 점검] 오류 없음. `s75` 우리 방법(새 코드): smelter stone_00·stone_02 성공(배울 단계 없음), stone_04 중; dark_wear stone_00 30분째. `b62`: me sm 10/18·dw 7/15, o1m sm 12/18·dw 8/16. 방법 변경(아직 실행에 안 들어감, dev에 commit): 가설이 ground "nothing"으로 골라졌는데 weighed 목록에 근거 있는 후보가 있으면 프로그램이 한 번 다시 물어 근거 있는 후보를 먼저 시험하게 함(`designer/hypothesis.py`; `s73` dark_wear에서 "light 0" 후보를 네 번 지나친 문제).

- 12-26 18:45 [30분 점검] 오류 없음, 다시 건 것 없음. 짧은 시험 `s76`(dark_wear stone_02 실패 에피소드, 근거 있는 후보 먼저): 첫 가설이 "In light at least 12 at a stone block, doing keys attack on a stone block leads to gain cobblestone"(프로그램이 light ≥12를 읽음), 계획 "save_then_thing@1824", e1 중(rollout 1개는 crash 뒤 재시도). `s75` 우리 방법: smelter stone_04 40분째, dark_wear stone_00 58분째. `b62`: 30분 동안 끝난 것 없음(me sm 10/18·dw 7/15, o1m sm 12/18·dw 8/16).

- 12-26 19:20 [30분 점검] **내 잘못을 찾음: 멈춘 실행들의 STEVE-1 server 42개가 남아 GPU 메모리를 잡고 있었음**(가장 오래된 것 42시간; `pkill -s <sid>`로는 server가 안 죽음 — 각자 다른 session). 오늘 오후의 `CUDA out of memory` crash(s74, s71 smelter loop, s76)는 다른 사용자가 아니라 이것 때문. 살아 있는 6개(port 30000, 30400, 31600, 32000, 41000, 41400)만 두고 pid로 정리 → GPU 4–7 메모리 79–88 → 30–41 GiB. 짧은 시험 `s76`(dark_wear, 근거 있는 후보 먼저): 첫 가설 "light at least 12 …", 조건 쪽 rollout 3개(1개 task 성공) 뒤 다른 쪽 rollout이 OOM으로 3번 죽어 loop가 멈춤(새 규칙대로) → `s76b`로 다시(GPU 6). WALL-E 2.0 `w2f_sm`(GPU 6)·`w2f_dw`(GPU 4) 이어서 다시 검. `s75` 우리 방법: smelter stone 4개 끝(stone_08 중), dark_wear stone_00 13,600 step째. `b62`: 변화 없음.

- 12-26 19:25 남길 것: 이어서 건 WALL-E 2.0 두 실행이 멈출 때 돌던 `o1_stone_02`를 건너뛰고 `o1_stone_04`부터 시작함("3 episodes to play") — 중간에 끊긴 task가 다시 돌지 않는 것으로 보임. 두 world의 stone_02는 따로 다시 돌려야 하고, 멈춰 둔 flint_age의 기록 기반 두 실행도 이어 걸 때 같은 것을 확인할 것.

- 12-26 19:45 [30분 점검] 오류 없음, 남은 server 없음(13개 모두 살아 있는 실행의 port). **`s75` dark_wear(실제 학습 실행): stone_00 실패 14,476 step($3.06) → failure point cobblestone 1 → 첫 가설 "In light at least 10, facing a smooth grey stone block, doing attack … leads to gain cobblestone"**(프로그램이 light ≥10을 읽음; 계획 "save_then_thing@245 / @420 / search"), e1 중. `s75` smelter: stone 5개 끝(4 성공, 배울 단계 없음) → iron_00 중. 짧은 시험 `s76b`(dark_wear stone_02): 첫 가설 "In light at least 14 …", e1 중. WALL-E 2.0: `w2f_dw` stone_04 실패(7개 중 6 성공) → stone_06, `w2f_sm` stone_04 중. `b62`: me sm 10/18·dw 7/16, o1m sm 12/18·dw 8/16. GPU 4–7 메모리 35–59 GiB, 사용률 93–99%, load 44.

- 12-26 20:15 [30분 점검] 오류 없음, 다시 건 것 없음, 남은 server 없음. 30분 동안 끝난 에피소드와 새 판정 없음: `s75` dark_wear e1 "light at least 10"(37분째), `s75` smelter iron_00 첫 에피소드(57분째), 짧은 시험 `s76b` e1 "light at least 14"(50분째), WALL-E 2.0 `w2f_sm` stone_04·`w2f_dw` stone_06, `b62` 네 실행(me sm 10/18·dw 7/16, o1m sm 12/18·dw 8/16).

- 12-26 20:55 [30분 점검] **`s75` dark_wear(실제 학습 실행): 첫 실패에서 첫 실험으로 빛 rule 저장** — stone_00 실패 14,476 step → e1 "In light at least 10 … attack smooth grey stone block leads to gain cobblestone" **Supported: 2/3 대 0**(다른 쪽은 실패한 에피소드의 56턴), task도 rollout에서 성공; Generalized "Gaining cobblestone from stone blocks follows when an ambient light level of at least 10 holds at the targeted stone block…"; 실험 1번, 에피소드 7개, 39,893 step, $10.71, 83분 → stone_02로. **environment에 관한 발견(짧은 시험 `s76b`)**: "light at least 14"가 Refuted 0/3 — rollout이 지상에서 state line "light 15"를 확인하고 돌을 깼는데 cobblestone이 안 나옴. `rule_hits.jsonl`: 그 네 번 모두 **밤**(daytime 14,494–15,190)이고 rule이 본 빛은 0. world의 rule은 게임의 실제 밝기(밤에는 하늘빛이 줄어듦)를 보고, state line의 "light"는 밤에도 15로 나옴. 즉 지상에서는 밤이면 돌이 안 나오고, 그것은 "light"가 아니라 같이 보이는 "sun brightness"로만 읽힘. 실제 게임의 동작 그대로라 설정을 바꾸지 않았음(바꾸면 이 world의 모든 행을 다시 돌려야 함 — 사용자 결정 사항). `s75` smelter iron_00 첫 에피소드 97분째. WALL-E 2.0: `w2f_sm` 7개 끝(6 성공), `w2f_dw` 9개 끝(8 성공). `b62`: me sm 10/18·dw 7/16, o1m sm 12/18·dw 8/17.

- 12-26 21:15 [30분 점검] 오류 없음, 남은 server 없음. `s75` smelter **iron_00 실패 24,000 step($3.58)** → failure point iron_ingot → e1 "화로 앞을 넓게 파서 트인 공간에서 smelt"(석탄·빛이 아님; 이 실행에는 18:15의 '근거 있는 후보 먼저'가 없음 — 판정과 다음 가설을 봄). `s75` dark_wear: rule 1개 저장 뒤 stone_02 중. 짧은 시험 `s76b`: "light at least 14" Refuted(밤) 뒤 e2 "light 15". 방법 변경(dev에 commit, 다음 묶음부터): 해 본 조합의 표에 명령이 물건 이름을 부르지 않는 작업(캐기)의 턴도 넣음 — 판정이 이미 읽은 작업 턴을 값(light, sun_brightness, height …)과 함께. WALL-E 2.0: `w2f_sm` 7개(6 성공), `w2f_dw` 9개(8 성공). `b62`: me sm 10/18(gold_00 5시간째)·dw 7/16, o1m sm 12/18·dw 8/17.

- 12-26 21:45 [30분 점검] 오류 없음, 남은 server 없음. `s75` smelter iron_00의 loop: 실패한 에피소드는 **coal로 17번 smelt, 모두 좁은 지하 굴에서 실패**(light 3–13) — 이번에 걸린 것은 화로 위가 트여야 한다는 rule(과 불빛)일 가능성이 큼. e1·e2 "화로 앞을 넓게 파서 트인 공간에서 smelt"(ground: "no room to put the furnace down" 메시지와 좁은 굴 화면) 둘 다 Unclear — 준비가 안 됨(흙 한 칸만 팜), e3 "coal 대신 planks"(근거 nothing). `s75` dark_wear: stone_02 60분째. 짧은 시험 `s76b` e2 "light 15" 55분째. WALL-E 2.0: `w2f_sm` 8개(7 성공), `w2f_dw` 9개(8 성공; iron_00 60분째). `b62`: me sm 11/19·dw 7/16, o1m sm 12/18·dw 8/17.

- 12-26 22:25 [30분 점검] **문제 찾음: 저장한 rule이 다음 task를 그르침(dark_wear)** — `s75` dark_wear stone_02(빛 rule을 가진 첫 task)가 14,400 step 실패: agent가 **곡괭이를 만들지 않고**(craft는 planks, crafting_table, stick 3번뿐) 밝은 곳의 돌을 맨손으로 12,000 step 침. 저장된 문장 "In light at least 10 … attack smooth grey stone block leads to gain cobblestone" / "Gaining cobblestone from stone blocks follows when … light … at least 10"에 실험의 모든 rollout이 들고 있던 wooden_pickaxe가 빠져 있음. 고침(dev): Supported 문장에 얻은 턴마다 손에 든 것을 프로그램이 읽어 붙임("In every turn that gave the item the agent held wooden_pickaxe; the work without it was not tested"), 일반화는 조건만 넓히고 작업에 쓴 도구는 남기게 함. 그 실행의 loop는 이 실패에서 e1 "light at least 10 …, holding a wooden_pickaxe" 중(스스로 고칠 수 있는지 봄). 짧은 시험 `s76b` 끝: "light 15" Supported 3/3 대 0/3 → 경계를 15로 저장(실제 10; 낮에만 시험). `s75` smelter iron_00 loop: e3 "planks" Refuted, e4 "furnace를 손에 듦"(근거 없는 후보로 감). WALL-E 2.0: sm 8(7 성공)·dw 9(8 성공). `b62`: me sm 11/19·dw 7/16, o1m sm 12/18·dw 8/18.

- 12-26 22:55 [30분 점검] **문제 찾음: 틀린 rule이 저장됨(smelter)** — `s75` smelter iron_00 loop의 e4 "a furnace is held in the hand → smelt … leads to gain iron_ingot"가 Supported 2/3, Generalized "Smelting … follows when an operable smelting workstation is held in the agent's main hand". 실제: 세 rollout 모두 furnace를 든 채 T244에 smelt 실패, T245에 뒤로 돌아 트인 쪽을 보고, T246에 성공 — 달라진 것은 손이 아니라 자리. 원인 둘: (가) 가설에 다른 쪽이 없으면 프로그램이 턴을 읽지 않고 Designer의 occurrence 판단만으로 Supported가 났음, (나) 같은 rollout 안에서 조건이 성립한 채 실패했다가 뒤에 성공한 경우를 가리지 않았음. 고침(dev): 결과가 item이면 항상 프로그램이 턴을 읽음; 얻은 rollout이 모두 "조건이 성립한 채 먼저 실패 → 나중에 얻음"이면 Unclear로 하고 그 두 턴을 다음 후보로 적음. **멈춤(내가 건 것, 결과 보존)**: `s75` smelter(틀린 rule이 store에 들어감), `s75` dark_wear(곡괭이가 빠진 rule이 store에 있음); 그 server 4개 정리. 가설이 조건을 state line의 field로 적게 하는 프롬프트도 이번에 넣음(22:15 보고에서 '넣었다'고 한 것은 그때는 아직 안 넣은 것이었음). **짧은 시험** tag `batch-1226-s77`: smelter iron_00 실패 에피소드(`wk_s77_sm`, GPU 7), dark_wear stone_02 실패 에피소드(맨손으로 친 것; `wk_s77_dw`, GPU 6). WALL-E 2.0: sm 8(7 성공)·dw 9(8 성공). `b62`: me sm 11/19·dw 7/16, o1m sm 12/18·dw 8/18.

- 12-26 23:15 [30분 점검] 오류 없음, 남은 server 없음. 짧은 시험 `s77`: **smelter**(coal로 17번 실패한 iron_00) 첫 가설 "In light at least 12, doing smelt iron_ingot fuel coal leads to gain iron_ingot"(프로그램이 light ≥12를 읽음; 비교 단계가 "천장이 막힌 지하 굴 → 하늘이 트인 곳"도 후보로 냄), e1 20분째. **dark_wear**(맨손으로 돌을 친 stone_02): failure point가 "wooden_pickaxe 1"로 잡히고 "no turn worked on a source of wooden_pickaxe: not a failure to learn from"로 끝남 — 옳은 판단(곡괭이를 안 만든 것이지 world의 rule에 걸린 것이 아님). 도구가 문장에 남는지는 이 에피소드로 볼 수 없어, `s75`의 stone_00 실패 에피소드(곡괭이로 어두운 곳의 돌을 친 것)로 다시 검(`wk_s77_dw2`, GPU 6). WALL-E 2.0: `w2f_sm` 9개(8 성공), `w2f_dw` 9개(8 성공; iron_00 2.5시간째). `b62`: 변화 없음(me sm 11/19·dw 7/16, o1m sm 12/18·dw 8/18).

- 12-26 23:45 [30분 점검] 오류 없음, 남은 server 없음. 짧은 시험 `s77` smelter(coal로 17번 실패한 iron_00): e1 "light at least 12 + coal" — 조건 쪽 3/3, **조건 없는 쪽도 2/3에서 얻음 → Unclear**(빛이 차이가 아님을 프로그램이 가려 틀린 rule을 저장하지 않음; 두 쪽 모두 restart 뒤 다른 자리에서 smelt함), e2 "옆으로 두 칸 이상 트인 동굴 공간" NOT TESTED(준비 안 됨; 이번에도 state line의 field로 적히지 않음). `s77` dark_wear(stone_00 실패 에피소드): 첫 가설 "In light at least 10, mining a smooth grey stone block **with a wooden pickaxe** leads to gain cobblestone", e1 중. WALL-E 2.0: sm 9(8 성공)·dw 9(8 성공; iron_00 3시간째). `b62`: me sm 11/19·dw 7/17, o1m sm 12/19·dw 8/18.

- 12-27 00:05 **방법 변경(사용자 12-26: "우연히라도 성공한 적이 있으면 그렇게 하고, 한 번도 없으면 실패에서 바꾸는 게 좋겠다")**: 이 failure point의 rollout 중 item을 얻은 것이 있으면 다음 실험은 그 rollout의 얻기 직전 save에서 시작 — 한쪽은 같은 작업을 그대로, 다른 쪽은 그 자리에서 성립해 있던 것 하나를 빼고 같은 작업(`loop.from_success`, `Loop.success_at`; 한 failure point에 3번까지). 성공이 없으면 전처럼 실패한 상황을 바꿈. 시험: tag `batch-1226-s78`, `s77` smelter loop의 상태(e1 light Unclear 3/3 대 2/3, e2 NOT TESTED)를 이어받아 e3부터 — "from a success: e1_r3 T247, save at step 10839"로 시작함(`wk_s78_sm`, GPU 7). `s77` smelter는 멈춤(내가 건 것). `s77` dark_wear(stone_00 에피소드): e1 "light at least 10 … with a wooden pickaxe" 중.

- 12-27 00:25 [30분 점검] 짧은 시험 `s78`(성공에서 시작)에서 문제: e3의 한쪽(성공을 그대로 다시 하기)이 0/3 — 가설 단계가 그 쪽의 명령을 smelt 하나로만 적었고, save는 smelt 한 턴 앞(걷고 파는 100 step)이라 rollout들이 다른 자리에서 smelt함 → "Refuted"(잘못). 고침: 한쪽의 명령은 프로그램이 정함(성공한 rollout의 save부터 얻은 턴까지의 명령 그대로), 다른 쪽은 그 앞부분 + 가설이 빼는 것 + 작업. `s78` 멈춤(내가 건 것), tag `batch-1226-s79`로 같은 상태에서 다시(`wk_s79_sm`, GPU 7). `s77` dark_wear e1 "light at least 10 … with a wooden pickaxe" 65분째. WALL-E 2.0: sm 9(8 성공; iron_00 100분째)·dw 9(8 성공; iron_00 3.7시간째). `b62`: me sm 11/19·dw 7/17, o1m sm 12/19·dw 8/18. 남은 server 없음.

- 12-27 00:50 [30분 점검] **짧은 시험 `s77` dark_wear 통과**(stone_00 실패 에피소드): e1 "In light at least 10, mining a smooth grey stone block with a wooden pickaxe leads to gain cobblestone" **Supported 3/3 대 0/3**, Generalized "Gaining cobblestone from stone blocks **with a wooden pickaxe in hand** follows when an ambient illumination of at least 10 …" — 도구가 문장에 남음; 실험 1번, 58분. → **dark_wear 7 task 학습을 새 코드로 다시 검**: tag `batch-1227-s80`, `wk_s80_dw`, GPU 6. 짧은 시험 `s79` smelter(성공에서 시작): e3 성공을 그대로 다시 하기가 1/3(명령은 그대로 따랐는데 같은 save에서 smelt가 실패한 rollout이 있음 — 다시 하기가 결정적이지 않음), Unclear; e4는 새 성공 `e3_r1`에서 시작, 진행 중. 확인: 이 world의 불빛 rule은 "화로에서 2칸 안에 불꽃(횃불 등)"이고 내가 "빛 12 이상"이라 불러 온 것은 그 근사였음(`configs/worlds/smelter.yaml`). WALL-E 2.0·`b62`: 30분 동안 끝난 것 없음. 남은 server 없음.

- 12-27 01:15 **사용자 결정(12-27): 과한 조건의 rule은 빼는 쪽을 고민 → 거기서 우리 방법이 찾는지 확인하고 본 실험 수치도 뽑을 것; 우리 수치 먼저; 병렬로 더 빠르게.** 새 world `smelter_b`(config `configs/worlds/smelter_b.yaml`): smelter에서 "화로 위가 비어야 한다"(F3)를 끄고 불꽃 rule을 4칸(화로 옆 block light 10 이상; 전에는 12 = 2칸)으로 넓힘; 연료 rule과 도구 마모는 그대로. 사람이 쓴 world knowledge `wk_handwritten_smelter_b.json`(4항목). 옛 `smelter`와 그 결과는 그대로 둠. tag `batch-1227-s81`. **우리 방법 학습 7 task를 world마다 worker 3개로 병렬**: `smelter_b`(`wk_s81_smb`, GPU 7·5·4, port 45000~), `dark_wear`(`wk_s80b_dw`, `batch-1227-s80`, GPU 6·4·5, port 46000~). 병렬이라 같은 level의 task들은 서로의 rule을 받지 못하고 시작함(순서가 달라짐 — 수치에 적을 것). 멈춤(내가 건 것): 짧은 시험 `s79`(옛 smelter), worker 1개짜리 `s80_dw`. 스크립트 시험 `check_world.py smelter_b` 도는 중.

- 12-27 01:20 [30분 점검] 건 지 5~10분이라 결과 없음. 새로 건 것(`batch-1227-s81`): `smelter_b`에서 기억 없음 3개(o1_iron_01/03/05, `test_nomem_smb.log`)와 사람이 쓴 world knowledge 3개(`hand_smb.json`, table_runs) — "기존 방식으로는 못 풀고 rule을 알면 푼다"의 확인(사용자 12-27: 기존에는 못 푸는 문제여야 함). 우리 방법 학습: `smelter_b` stone_00은 바로 성공(배울 실패 없음) → stone_06으로; `dark_wear` 돌 3개 진행 중. 바로잡음: 병렬 worker들은 같은 world knowledge 파일을 쓰고 agent는 매 턴 다시 읽음(`executor/extras.py refresh`, 쓰기는 flock + os.replace) — "서로의 rule을 못 받는다"는 앞의 말은 틀림. `check_world.py smelter_b` 도는 중. `b62`: me sm 11/20·dw 7/18, o1m sm 12/19·dw 8/18; WALL-E 2.0 sm 8/9·dw 8/10. server는 모두 살아 있는 실행의 것. 사용자 지시: 실험을 걸 때마다 무엇을 걸었는지 브리핑.

- 12-27 01:25 사용자: "불필요한 실험 돌리느라 필요한 게 오래 걸리게 하지 마" → 옛 `smelter`의 기록 기반 실행 셋을 멈춤(내가 건 것; 결과는 그대로): MineEvolve `b62_sm`(20개 끝), Optimus-1 memory `b62_sm`(19개 끝), WALL-E 2.0 `w2f_sm`(9개 끝), 그 STEVE-1 server 3개(port 30000, 30400, 39200). 옛 `smelter`는 본 실험 수치에 쓰지 않음. 남긴 것: `dark_wear`의 기록 기반 셋(본 실험 행), 우리 방법 학습 둘, `smelter_b` 확인(기억 없음 3, 사람이 쓴 world knowledge 3, 스크립트 시험).

## 실험 전에 통과해야 하는 것 (12-23 사용자 지시: 고칠 것을 먼저 다 고치고 돌린다. 도는 중에 문제가 보이면 멈추고, 고치고, 다시 돌린다. 30분마다 점검)

기준: 설정은 **실제로 사람이 플레이하는 게임**. 다르게 두는 것은 몬스터 끔 하나(조준이 필요하고 대상이 움직임). Optimus-1의 설정이나 옛 실험의 설정은 기준이 아님. 실제 게임과 다른 설정으로 돈 실행은 쓰지 않음(`s1`은 그래서 11:45에 전부 멈춤: 용암 제거 켜짐, 광석 3배).

| # | 무엇 | 상태 |
|---|---|---|
| 1 | 용암: 제거하지 않음(`hazards.lava: on`) | 고침. 게임 안 확인 전 |
| 2 | 광석 개수: 실제 게임 그대로(`--ore 1`이 기본값) | 고침 |
| 3 | night vision 끔, 낮밤과 날씨 흐름, 인벤토리 유지 끔, 숨은 광석 끔, 곡괭이 자동 선택 끔 | 설정은 들어감. 숨은 광석과 자동 선택은 에피소드 시작 로그 `[game] in effect:`로 확인할 것 |
| 4 | 상태 줄: 빛, 하늘의 빛, 하늘이 보이는지, 비, 해의 밝기, 배고픔, 숨, 손에 든 것과 닳은 정도(`MM_OBS=full`, 모든 행 같음) | 고침. 에피소드의 프롬프트 원문으로 확인할 것 |
| 5 | 사람이 쓴 world knowledge의 머리말: "이 world를 아는 사람이 쓴 rule" | 고침, 출력 확인함 |
| 6 | 제련 명령: 연료를 agent가 고름(`fuel`), 숯을 알아서 만들지 않음, 화로는 가진 곡괭이로 회수(`MM_TOOLS=ours`, `tools/craft_helpers.py smelt_ours`) | 고침. 게임 안 확인 중 |
| 7 | 블록 놓기 명령 `place`(앞 한 칸의 바닥에 놓음): 받침, 횃불 | 새로 넣음. 게임 안 확인 중 |
| 8 | equip이 hotbar가 차 있으면 아이템을 버리던 것 | 고침(`equip_nodrop`을 새 environment에서 켬) |
| 9 | 확인 스크립트가 낮밤 설정을 끈 뒤에 읽던 것 | 고침. 게임 안 확인 중 |
| 10 | 평가용 rule 기록이 게임의 난수를 쓰던 것 | 고침(기록 전용 난수) |
| 11 | 실험이 도는 폴더를 고치면 뒤에 시작하는 에피소드에 섞여 들어감 | **남음**: 배치마다 tag의 checkout에서 돌리게 할 것 |
| 12 | 시간 제한(Optimus-1 값: 돌 6분, 철 10분, 뒤 그룹 30분) | **남음**: rule을 지키면 더 걸림. 사람이 쓴 world knowledge 행의 소요 시간을 재서 정함(첫 실행이 이 측정) |
| 13 | 미리 계획 세우기(모든 행) | 유지: agent가 task를 step으로 나누는 부분이고 모든 행에 같음 |
| 14 | 사람이 쓴 rule 문장이 새 명령과 맞는가(화로는 서 있는 칸에 놓임 → 횃불은 서 있는 곳 옆에) | **남음**: 게임 안 확인 결과를 보고 문장을 맞춤 |

environment 이름의 `_v2`는 실제 게임 설정으로 다시 만든 판이라는 표시(도는 배치의 파일을 덮어쓰지 않으려고 붙임). 구성이 정해지면 이름을 정리함.

## 세 행 점검 `s1` (**쓰지 않음**: 실제 게임과 다른 설정이라 11:45에 멈춤; 12-23 11:32 시작; tag `batch-1223-s1` = `7fe31a1`)

목적: environment가 실험에 맞는지 본 실험 전에 확인. (가) 기억 없음 행이 rule에서 막히는가, (나) 사람이 쓴 world knowledge 행은 푸는가, (다) record 기반 행은 막히는가(학습이 필요해 (가)(나) 뒤에).

- environment: `mine_smelt` = CAVE(받침) + WEAR(닳은 도구) + FLAME(화로 옆의 불) + FUEL(철·금은 석탄이나 숯). 설정은 `setup/compose_envs.py --only mine_smelt`가 만듦. jar sha256 `5407848796f37b1f`, config sha256 `c8075d75d4834c66`.
- 기준 environment: `standard_n3`(표준 게임, 광석 개수만 3배). jar sha256 `8c98960786166a55`.
- 게임 설정(두 environment 같음): 몬스터 끔, 인벤토리 유지 끔, night vision 끔, 낮밤과 날씨 흐름, 숨은 광석 끔, 곡괭이 자동 선택 끔, 광석 개수 3배.
- task 10개(seed offset 0): `o1_stone_01, 08`, `o1_iron_01, 13`, `o1_gold_05, 01`, `o1_redstone_01, 03`, `o1_diamond_05, 01`.
- 행과 주문: `s1_standard_n3_nm`(baseline), `s1_mine_smelt_nm`(baseline), `s1_mine_smelt_hw`(ours + `--knowledge handwritten_mine_smelt`, 학습 없음). 주문 목록 `run_data/state/s1_*.json`.
- 실행: `MM_DATA=/home/rag/data MM_SCRATCH=off MM_PYTHON=/opt/conda/envs/mcagent/bin/python python scripts/table_runs.py run_data/state/s1_<행>.json --world cw_<environment> --gpus 4,5,6,7 --port 43000|44000|45000 --stagger 60`.
- **주의**: `mine_smelt`의 게임 안 확인(`worlds_check/mine_smelt_1223a`)이 끝나기 전에 걸었음. 확인이 실패하면 `mine_smelt` 두 행은 버리고 고친 뒤 다시 돎.
- 11:33 `long_chain`의 게임 안 확인이 188번째 조작에서 시뮬레이터 응답 시간 초과로 죽음(rule과 무관; 그때 시뮬레이터 여러 개가 함께 뜨는 중이었고 부하 50~57). 실행이 가라앉은 뒤 다시 돎.

## 멈춘 실행 (A1; 12-23 07:01에 전부 멈춤, 07:22쯤 컨테이너 재시작)

| 실행 | 주문 | 끝난 수 | 성공 | 과부하 시간대(06:05~07:01)에 돌던 것 |
|---|---|---|---|---|
| dark_stone, ours | `q21h_ds_w` | 12/12 | 9 | 없음 |
| dark_stone, 사람이 쓴 world knowledge | `q21h_ds_k` | 12/12 | 11 | 없음 |
| dark_stone, 기억 없음 | `q21h_ds_b` | 4/12 | 3 | 1개 |
| dark_stone, records / MineEvolve | `q21h_ds_r`, `q21h_ds_m` | 0/12, 0/12 | – | 1개(시작만) |
| dark_burnout_v2, ours | `q21h_db2_w` | 12/12 | 11 | 없음 |
| dark_burnout_v2, 사람이 쓴 world knowledge | `q21h_db2_k` | 7/12 | 7 | 2개 |
| dark_burnout_v2, 기억 없음 / records | `q21h_db2_b`, `q21h_db2_r` | 0/12, 0/12 | – | – |
| 새 world 빠른 확인과 학습 | `q24q_*`, `q24r_*`, `q24me_*`, `q24_mf` | 0 | – | 전부. 결과로 쓰지 않음 |

끝난 수와 성공은 이전 세션이 로그에서 센 값입니다(이번 세션은 다시 세지 않음). 이 실행들은 옛 설정(숨은 광석 규칙 켜짐, 항상 낮, night vision)이라 새 표에는 들어가지 않습니다.

## HANDOFF와 다른 점 (코드와 데이터에 대 본 것)

1. "시뮬레이터 140개가 동시에 떠서 부하 392": 가드 로그의 동시 실행 수는 96~113이고, 이전 세션은 CPU를 20~30코어만 썼다고 쟀습니다. NAS 쓰기는 이번에도 1.3MB/s(20MB), 로컬은 1.3GB/s. 부하의 큰 몫은 NAS를 기다리는 프로세스였을 가능성이 높습니다. 로컬에서 동시 실행 상한을 다시 잽니다(D4).
2. "로컬로 옮김(07:20)"이라는 TABLES의 줄은 사실이 아니었습니다. 복사는 3MB에서 끊겨 있었습니다. NAS는 읽기도 느립니다(`.git` 6MB에 13분).
3. "WALL-E 2.0의 포팅이 검증돼 있다": 없습니다. 저장소 확인만 했고 코드는 받지 않았습니다. 새로 만들어야 합니다.
4. 좀비 5,000개: 재시작 뒤 0개. PID 1이 `sleep infinity`라 끝난 프로세스를 치우지 않습니다. Mac 의견이 맞습니다. 설치 문서에 `docker run --init`을 적습니다.
5. main에 직접 push: GitHub의 main이 보호돼 있어(PR 필수, 관리자 포함) 거부됩니다. "main 하나만, 자주 push"가 지금 설정으로는 안 됩니다(아래 정할 것 1).
6. Python 환경: 코드가 쓰는 `/opt/conda/envs/mcagent`는 이미 로컬 디스크의 `mcagent_orig`를 가리킵니다(import 4초). NAS의 `conda_envs/mcagent`는 쓰지 않습니다(이번 세션이 실수로 그것으로 돌렸다가 import에서 7분 넘게 멈춤). 실행 경로는 `paths.PYTHON` 한 곳으로 모았습니다.

## 가져올 것 / 새로 쓸 것 / 버릴 것 (초안)

코드는 전부 14,000줄입니다. 의견: 저장소를 새로 만들거나 처음부터 다시 쓰지 않고, main 안에서 구조를 바꾸는 쪽이 낫습니다. 이유: 양이 작아 옮기는 비용이 없고, 아래 "가져올 것"은 게임 안에서 맞춰 본 부분이라 다시 쓰면 같은 확인을 또 해야 합니다.

| 구분 | 무엇 | 파일 |
|---|---|---|
| 가져옴 | 시뮬레이터 실행과 에피소드 하나 | `domains/minecraft/world/`(episode, save, replay, staging, private_world, benchmark), `setup/setup_env.sh` |
| 가져옴 | agent(VLM 턴, STEVE-1, 제작 도우미) | `domains/minecraft/agent/` |
| 가져옴 | 환경을 설정 파일에서 만들기, 게임 안 확인 | `setup/build_world.py`, `build_world_jar.py`, `world_start.py`, `scripts/check_world.py`, `rule_hits.py` |
| 가져옴 | baseline 둘 | `memory/optimus1_memory.py`, `experiments/optimus1/`, `memory/mineevolve_memory.py` |
| 가져옴 | LLM 호출과 비용 기록 | `llm/` |
| 가져옴 | 실행 줄 세우기, 집계 | `experiments/chain.py`, `scripts/table_runs.py`, `stage_scores.py`, `table_cells.py` |
| 고쳐 씀 | 방법(모듈 다섯이 따로 꺼지게, draft의 용어로) | `experiments/ours_loop.py`(1,059줄), `designer/` |
| 고쳐 씀 | 관측의 묶음(넓게, 모든 행에 같게) | `domains/minecraft/episode_log.py`, `vlm_agent.py` |
| 고쳐 씀 | 설정(숨은 광석, 낮밤, night vision, 몬스터, 광석 배수) | `world_start.py`, world 설정 |
| 새로 씀 | WALL-E 2.0 행, 새 환경의 규칙, 재현 문서 | – |
| 보관(tag에 남기고 main에서는 뺌; 목록을 보여 준 뒤) | 옛 world 설정 약 50개, `hyperparams_q19~q24`, `scripts/bottleneck/`, `test_darkore*`, `build_darkore_jar.py` 등 jar 하나짜리 빌드, `phase1.py`/`phase2.py`, `worldsim/` | – |

## 코드 이름 → draft 이름 (A5; 표만 만듦. 사용자가 본 뒤에 바꿈)

| 코드의 이름 | 어디 | draft의 이름 | 메모 |
|---|---|---|---|
| world, `configs/worlds/`, `cw_<이름>` | 설정, 결과 폴더 | environment | draft에서 world는 개념(전이 T), environment는 실험 설정의 이름 |
| turn, command, turn row | `episode_log.py`, `terms.py` | step | draft의 step은 "목표가 있는 행동 단위"(예: 돌 캐기) = agent의 명령 하나 |
| step (게임의 조작 한 번, 1분 = 1,200) | 전체 | tick | **확인 필요**: 지금 코드의 step은 draft의 step과 다른 것을 가리킴. 그대로 두면 표의 "step 수"가 헷갈림 |
| milestone, segment, sub-goal | `milestones.py`, `terms.py` | (draft에 없음) | step으로 나누기(모듈 1)의 단위. draft에서 step의 열과 같은 것인지 정해야 함 |
| failure point | `ours_loop.py` | failed step | |
| restart point | `ours_loop.py` | 실패한 step으로 돌아가기(모듈 2) | |
| hypothesis의 situation / action / result | `hypothesis.py` | condition / step / outcome | draft: h = (a, c, e) |
| observation fields (빛, 손에 든 것, 높이) | `episode_log.py`, `OPTIMUS_VLM_LIGHT/HAND` | property | |
| change (실험에서 agent에게 주는 지시) | `executor/extras.py` | test (draft에 이름 없음) | |
| rollout, experiment, verdict | `ours_loop.py`, `judge.py` | test, 시도 횟수 n | |
| World Knowledge, `wk_*.json` | `memory/world_knowledge.py` | world knowledge | 소문자 |
| `wk_oracle_*`, `ours_oracle_*`, Ground Truth | store, 결과 폴더 | World knowledge (hand-written) | GT, oracle이라는 말을 코드에서도 뺌 |
| baseline | `conditions.py` | no memory | Optimus-1 등 "baseline 행"과 헷갈림 |
| `optimus1_memory`, lessons, records | `memory/` | record (Optimus-1), MineEvolve | |
| Designer, Executor | 폴더 이름 | agent (draft는 둘로 나누지 않음) | 폴더 이름은 모듈 다섯의 이름으로 바꾸는 안 |
| `multi_primitive`, `multi_fire(_v2)`, `multi_mine` | world 설정 | Flint Age, Fading Fire, Hard Rock | 환경 구성이 정해진 뒤에 바꿈(A4) |

## 정리할 파일의 목록 (A6; 묶음별. 파일별 목록은 `git ls-files <경로>`; 사용자가 본 뒤에 처리. "보관" = main에서 빼고 tag `old-code-1223`에 남김)

| 묶음 | 파일 수, 크기 | 마지막 변경 | 무엇 | 권하는 처리 |
|---|---|---|---|---|
| `configs/worlds/` | 54개, 144KB | 12-23 | 규칙이 하나인 옛 world 49개 + `multi_*` 4개 + 공통 시작 | 새 환경 셋과 `vanilla`만 남기고 보관. 표에 쓴 옛 world(`dark_stone`, `blunt_pick_fast`, `dark_burnout_v2`)는 결과 대응표와 함께 보관 |
| `configs/hyperparams_q19~q24*`, `_l0~l2`, `_debug` | 18개, 86KB | 12-23 | 실험마다 복사해 고친 설정 | `hyperparams.yaml` 하나와 ablation 스위치로 합침. 나머지 보관 |
| `configs/starts/` | 43개, 30KB | 12-23 | 옛 world의 시작 지형 명령 | 새 환경이 쓰는 것만 남기고 보관 |
| `configs/rules/`, `configs/datapacks/` | 22개, 8KB | 12-23 | jar 규칙 설명, datapack 시험 | 새 환경이 쓰는 것만. `dp_test*`는 보관 |
| `scripts/bottleneck/` | 9개, 54KB | 12-23 | 12-08의 병목 실험과 표 | 보관 |
| `scripts/test_darkore*`, `test_wetstone`, `test_rule`, `test_world*` | 7개, 39KB | 12-23 | jar 규칙 하나씩의 게임 안 확인 | `check_world.py`로 합침. 나머지 보관 |
| `setup/build_darkore_jar`, `build_wetstone_jar`, `build_rule_jar`, `build_saveall_jar`, `build_world_jar` | 5개, 15KB | 12-23 | 규칙별 jar 빌드 | `build_world.py` + `build_world_jar.py`로 합침. `saveall`은 유지 |
| `experiments/phase1.py`, `phase2.py` | 2개, 27KB | 12-23 | 학습 / test 실행(이름이 뜻을 안 드러냄) | `train.py`, `test.py`로 고쳐 씀 |
| `worldsim/` | 5개, 26KB | 12-18 | 게임 없이 규칙을 흉내 내는 작은 world | 본 실험에 안 쓰면 보관 |
| `analysis/` | 8개, 89KB | 11-16 | 결과 페이지, 요약 표 | 표를 만드는 것만 유지 |
| `configs/suites/` | 13개, 74KB | 12-23 | 67개 task, 옛 world용 task 묶음 | `optimus1`만 유지 |
| md 파일 | README, ENVIRONMENT, EXPERIMENTS, STATUS, `worldsim/README.md`, `configs/worlds/_start_common.md` | – | – | 앞의 셋 + STATUS만 남김. STATUS는 본 실험이 끝나면 EXPERIMENTS에 합침 |

## 규칙의 출처 재확인 (B2, B3; `docs/rules/rules_verified.md`. 페이지를 다시 열어 읽은 것. 제가 표를 하나씩 검토하지는 않음)

| id | 규칙 | 재확인 | 라이선스에서 걸리는 것 |
|---|---|---|---|
| R01 | 작업대는 위에 지붕이 있어야 제작됨 (Valheim) | 확인. "위층 바닥은 지붕이 아니다"는 근거 없음 | 게임: 아이디어만 |
| R02 | 비를 맞으면 캐기가 느림 | 확인(숫자 없음), 출처 하나 | – |
| R03 | 젖으면 도구가 손에서 미끄러짐 (Don't Starve) | 확인. 젖은 정도 35 이상에서 "확률로" | 게임: 아이디어만 |
| R04 | 어두우면 캐기가 느림 | **약함**. 출처 넷 중 하나만 받치고 숫자 없음 | – |
| R05 | 도구가 닳을수록 캐기가 느림 | 확인 | – |
| R06 | 둘러싼 돌이 많을수록 캐기가 느림(100%→15%) | 확인, 출처 하나 | 출처가 All Rights Reserved |
| R07 | 계속 캐면 지쳐서 느려짐(한도 250, 쉬면 회복) | 확인 | 출처가 All Rights Reserved |
| R08 | 받침(통나무, 판자)이 없으면 무너짐 | 확인 | TerraFirmaCraft: EUPL-1.2 |
| R09 | 깊은 곳(y 48 아래)과 불 근처의 나쁜 공기 | y 48과 불은 EnviroMine 하나에만 있음. 그 페이지는 봇 확인이 뜨는 사이트라 **쓰지 않는 쪽**으로 둠 | 비상업 |
| R10 | 깊은 곳에서 화로와 횃불이 안 됨 | 확인(깊이 숫자 없음) | – |
| R11 | 화로는 불을 붙여야 켜짐 | 확인 | – |
| R12 | 연료마다 온도 한계(700~1300°C) | 연료 표는 확인. "구리는 1084°C"는 그 페이지에 없음 | Vintage Story: 아이디어만 |
| R13 | 화로 위가 비어 있어야 함(연기; Valheim) | 확인. 4초 뒤 멈춤, 위로 약 1m | 게임: 아이디어만 |

- 횃불이 시간이 지나면 꺼짐: 확인(TerraFirmaCraft 3일, Vintage Story 48시간). 비에 꺼짐: 확인(한 출처는 비가 아니라 물).
- 뒤 그룹(금, 레드스톤, 다이아몬드, 갑옷)에서 **처음** 만나는 규칙은 후보 13개에 없음. 가까운 것: 금 곡괭이로만 캐지는 것, 다이아몬드 곡괭이 등급, 레드스톤 횃불이 꺼짐, 갑옷 개수와 더위. 이 빈 곳을 겨냥해 더 찾아야 함(B4).
- 서로 부딪치는 짝: R04(횃불이 도움)와 R09(횃불이 해로움), R01(지붕이 있어야)과 R13(위가 비어야). 한 환경에 같이 넣지 않음.
- 못 연 곳: Better Than Wolves 위키(403). CurseForge는 요약을 거쳐 읽어서 인용문이 글자 그대로인지는 확인 못 함.
- All Rights Reserved인 출처는 설명을 읽고 규칙을 직접 구현하는 것은 되지만(코드와 파일을 쓰지 않음), 논문의 표에 그렇게 적어야 함.

## 관측의 묶음 (C2; 코드와 MineRL의 handler를 읽은 것. 아직 바꾸지 않음)

| property | 지금 agent에게 보이는가 | MineRL이 주는가 (필드) |
|---|---|---|
| 높이, 시작점에서의 위치, 보는 방향 | 보임 | `location_stats.xpos/ypos/zpos/yaw/pitch` |
| 체력 | 보임 | `life_stats.life` |
| 인벤토리 | 보임 | `inventory` |
| 빛 | 스위치(`OPTIMUS_VLM_LIGHT=1`)를 켠 실행에서만 | `light_level` |
| 손에 든 것과 닳은 정도 | 스위치(`OPTIMUS_VLM_HAND=1`)를 켠 실행에서만 | `equipped_items.mainhand`(type, damage, maxDamage) |
| 하늘이 보이는가 | 안 보임 | `can_see_sky` |
| 하늘의 빛 | 안 보임 | `sky_light_level` |
| 비 | 안 보임 | `is_raining` |
| 시간 | 안 보임 | 직접은 없음. `sun_brightness`가 낮밤을 따라 변함. 게임 시각은 명령으로 읽어야 함 |
| 배고픔, 숨 | 안 보임 | `life_stats.food/saturation/air` |
| biome, 온도, 강수 | 안 보임 | `biome_id`, `biome_temperature`, `biome_rainfall` |
| 주변 블록 | 화면으로만 | 필드 없음. 추가하려면 관측 handler(주변 블록 격자)를 켜거나 명령으로 읽어야 함. 확인 필요 |

- 권하는 안: 위 표의 "MineRL이 주는" 필드를 전부, 스위치 없이, 모든 환경과 모든 행에 같은 한 줄로 줌. 규칙에 맞춰 고르지 않음.
- HANDOFF의 "지금 관측에는 대부분의 condition이 없다"는 맞음: 하늘, 비, 시간, 주변 블록이 없음. 주변 블록이 condition인 규칙(받침, 화로 위의 빈 칸, 물과의 거리)은 주변 블록을 관측에 넣기 전에는 기준 2에 걸림.

## 정한 것

- 07:45 commit 안 된 변경 중 `results/.gitkeep` 삭제는 되돌림(실수로 보임).
- 07:47 tag `old-code-1223`은 PR 전의 로컬 병합 커밋(`55bf9e1`)을 가리킴. 내용은 main `a61e33c`와 같음.
- 07:50 새 실행의 결과와 run_data는 작업 위치의 `results/`, `run_data/`(git에 안 들어감)에 씀. `MM_DATA=/home/rag/data`로 둠(`official/` 등은 그 경로에 로컬 디스크로 붙어 있음).
- 07:50 과부하 시간대는 06:05부터로 잡음(HANDOFF는 06:20; 06:05에 건 실행이 55분 동안 하나도 못 끝남).
- 07:50 main이 보호돼 있어, 사용자가 정하기 전까지 작업 브랜치 `dev` 하나에 push하고 일의 단위마다 PR로 main에 합침.

## 돌아오면 정할 것

1. **main 보호.** 권하는 안: GitHub 설정에서 main의 "Require a pull request before merging"을 끔 → main에 바로 push하고 dev는 다시 지움. 이유: 혼자 쓰는 저장소이고 "main 하나만"과 맞음. 그 전까지는 dev + PR.
2. **새 구조를 어떻게.** 권하는 안: 새 저장소 없이 main 안에서 바꿈(위 표).
3. **보관으로 뺄 파일의 목록**(A6): 만들어서 보여 드린 뒤에 뺌. 지우는 것이 아니라 tag에 남음.
4. **코드 이름 → draft 이름 표**(A5): 만들어서 보여 드린 뒤에 바꿈.
5. **로컬의 지울 것**: `/home/rag/scratch/mm_work/_partial_copy_1223_0717`(끊긴 복사, 3MB), `_overlay`(백업에 쓴 사본, 1MB), `repo`(GitHub 12/08 clone, 2MB). 셋 다 내용이 main에 있음.
6. (없어짐) Python 환경은 이미 로컬에 있음.
7. **Flint Age**: 게임 안 시험 결과로 판단해 이유를 남김(사용자 지시대로).

## 다음 할 일 (순서대로)

1. 숨은 광석 끔과 곡괭이 자동 선택 끔을 `standard`에서 agent 에피소드 하나로 확인(작은 LLM 비용).
2. 관측 한 줄을 넓힘(하늘, 비, 하늘의 빛, 배고픔, 손에 든 것; 스위치 없이 모든 행에). 주변 블록과 시각을 꺼내는 방법 확인.
3. 광석 개수 N배(`java_patch`로 지형 생성의 개수만) + `standard`에서 N 재기.
4. 뒤 그룹의 빈 곳을 겨냥한 규칙 조사(B4) → 조합 후보 → 게임 안 시험(C1, C3) → 환경 구현(C7).
5. 옛 결과(NAS)에서 "내려간 뒤 올라온 에피소드의 비율" 세기.

## 막힌 것

- 없음.
