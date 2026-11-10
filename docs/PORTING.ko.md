# 엔진 공통 계약과 검증, v1

[SPEC.ko.md](../SPEC.ko.md)의 데이터·동작 규칙을 구체화한 문서다. 차이가 있으면
[영문 PORTING.md](PORTING.md)를 기준으로 한다. 저장소에는 Godot 4.7.1 기준 구현과 Python
검증 자료가 있으며, Unity·Unreal 구현은 포함하지 않는다.

## 1. 경계와 좌표

```text
게임/씬 어댑터 → 반복 조회 가능한 피드 → 이력·기하 계산 → 색상 있는 선분 → 렌더러·글로
             → 모델 정점·인덱스 배열 → 특징선 추출                   → 선택적 선 덤프
```

씬 탐색, 입력 장치, 카메라 컬링, GPU 자원, 작업 스레드 예약, 후처리 연결은 어댑터의 책임이다.
기하 계산에는 숫자 배열만 넘기며, 교환 파일에 씬 핸들을 넣지 않는다. 메인 스레드에서 변경되지
않는 메시 배열을 모은 뒤 작업 스레드에서 추출한다. 캐시 키는 모델 버전과 꺾임 각도를 구분한다.
Godot은 탁자의 48도 추출에 `@table`을 붙인다. 이전 작업이 실행 중일 때 모델이 바뀌면 새 키를 쓴다.

공통 좌표는 오른손 좌표계이며 미터·초·라디안, +X 앞·+Y 위·+Z 오른쪽이다. 방위 0은 +X이고,
양의 방위는 +Z 쪽을 향한다. 모델 점 `(x,y,z)`와 방위 `h`에 대해:

```text
forward(h) = (cos(h), 0, sin(h))
rotated(x,y,z,h) = (x*cos(h)-z*sin(h), y, x*sin(h)+z*cos(h))
world_point = contact_position + rotated(model_point, h)
```

게임 전체의 좌표를 바꿀 필요는 없다. 아래는 공통 좌표를 각 엔진의 관례에 연결하는 한 가지 규칙이다.

| 대상 관례 | 공통 위치 `(x,y,z)`의 변환 |
|---|---|
| Unity: +Z 앞, +Y 위, 미터 | `(z,y,x)` |
| Unreal: +X 앞, +Z 위, 센티미터 | `100*(x,z,y)` |

속도와 방향에도 같은 축 순열을 적용하되 단위 배율은 속도에만 적용한다. 회전은 오일러 각 복사
대신 기저 변환을 쓴다. 축 순열 `Q`, 단위 배율 `s`에 대해 로컬·월드 좌표가 모두 대상 관례를
사용한다면 `C = diag-block(s*Q,1)`, `대상 변환 = C*M*inverse(C)`다. 두 축 순열 모두 손잡이성을
뒤집으므로 노멀, 삼각형 정점 순서, 앞면 컬링을 함께 맞춘다. 다른 모델 축에는 별도의 변환이 필요하다.

엔진 관례의 공식 자료: [Unity 좌표계](https://docs.unity3d.com/6000.0/Documentation/Manual/QuaternionAndEulerRotationsInUnity.html),
[Unreal 좌표계](https://dev.epicgames.com/documentation/en-us/unreal-engine/coordinate-system-and-spaces-in-unreal-engine),
[Unreal 단위](https://dev.epicgames.com/documentation/en-us/unreal-engine/units-of-measurement-in-unreal-engine).
위 변환은 이 계약에서 선택한 연결 방식이며 대상 엔진을 실행해 검증한 결과는 아니다.

## 2. 스냅샷과 메시 교환

[snapshot.schema.json](../reference/fixtures/snapshot.schema.json)은 JSON Schema Draft 2020-12이고,
[snapshot.json](../reference/fixtures/snapshot.json)은 전체 예제다. 선택적으로 쓰는 교환·디버그 형식이며
기존 Godot 피드 API를 변경하지 않는다.

| 필드 | 규칙 |
|---|---|
| `version` | 정수 1. 지원하지 않는 버전은 거부 |
| `time` | 유한한 0 이상의 초. 뷰 갱신 delta는 별도 전달 |
| `origin` | `position: [x,y,z]`, `heading: 라디안` |
| `contacts` | `id`, `kind`, `position`, `velocity`, `heading`, 양수 `size` 필수. `beam`, `closing`, 모델 필드는 선택 |
| `rounds`, `runners`, `events` | SPEC 2장의 구조이며 벡터는 숫자 배열 |
| `terrain_contours` | 미터 단위 `level`, `ring: [[x,z],...]`. 닫는 마지막 정점은 반복하지 않음 |
| `shoals` | `[[[x1,z1],[x2,z2]],...]` 선분 쌍. Godot 피드에는 끝점 배열로 펼쳐 전달 |
| `models` | `model_key`를 키로 하는 객체. 모델마다 `vertices: [[x,y,z],...]`, `triangles: [[i,j,k],...]` |

빈 목록과 빈 `models`도 최상위 필드에 넣는다. 모든 수는 유한해야 한다. 접촉 ID와 탄 ID는 각각의
목록 안에서 중복이 없고 개체 생존 중 유지된다. 이벤트 ID는 중복 없는 0 이상 정수의 오름차순이며
한 세션의 새 이벤트 사이에서도 계속 증가한다. 스키마는 구조를 검사한다. `verify_porting.py --snapshot`은
ID·이벤트 순서·인덱스 범위·모델 참조·아핀 변환까지 검사한다.

선택한 삼각형 표면의 정점을 자식 변환까지 적용해 모델 로컬 좌표로 모으고, 표면별 인덱스에 누적
오프셋을 더한다. 원래 삼각형 순서와 정점 위치를 유지한다. 셀 병합은 이후에 수행한다. 보이지 않는
메시, 효과, 데칼 평면·쿼드, 제외한 하위 트리는 뺀다. 스켈레톤 변형이나 움직이는 자식의 추적은
규정하지 않는다. 캐시된 특징선은 추출 당시 메시 배열의 스냅샷이며 모양이 바뀌면 새 키로 만든다.

공통 접촉은 `model_key`와 `model_to_world`를 함께 사용하며 참조 모델이 존재해야 한다.
`model_to_world`는 행 우선 4×4 아핀 행렬로, 마지막 행은 `[0,0,0,1]`이고 열벡터에 작용한다.
마지막 열의 이동은 `position`과 일치한다. 전체화면 특징선은 전체 변환을 따르고 대체 실루엣은
위치와 방위를 쓴다. 탁자는 모델 기저를 정규직교화한 자세에 헤드업 회전과 표시 배율을 적용하며
모델 기저의 스케일을 버린다. 양쪽 뷰의 치수를 맞추려면 제작 스케일을 정점에 반영한다.
예제의 박스 스케일 행렬은 전체화면 아핀 변환 규칙을 시험하기 위한 것이다.

같은 프레임의 피드 조회는 데이터를 소비하지 않으며 반복 가능해야 한다. 이벤트는 첫 조회자가
제거하지 않고 모든 독자가 읽을 수 있게 유지한다. 전체화면 활성화 시 이미 있던 이벤트는 읽은
것으로 표시하며 이후 ID만 애니메이션한다. 지형 등고선은 뷰 setup 때 읽고, 정적 격자를 다시
만들어도 재조회하지 않는다. 지형이 바뀌면 뷰를 재초기화한다. 리플레이 되감기는 새 뷰·이력과
새 이벤트 ID 세션으로 시작한다.

## 3. 실루엣과 특징선

`holo_geometry.silhouette`은 `(n,2,3)` 형태의 선분 끝점을 반환한다. 아래 치수는 미터다.
기하 비교에서 선분 순서와 끝점 방향은 무관하다.

함선 길이 `L`, 폭 `B`(생략 또는 0이면 `0.13*L`)에 대해 `h=L/2`, `b=B/2`,
`F=0.06*L`, `T=0.12*L`이다. 닫힌 선체 xz 윤곽은:

```text
(h,0), (.62*h,b), (-.9*h,b), (-h,.7*b), (-h,-.7*b), (-.9*h,-b), (.62*h,-b)
```

y=0과 y=F에 윤곽을 그리고 대응 정점을 연결한다. 바닥 중심 `(-.04*L,F,0)`, 크기
`(.22*L,T,.55*B)`의 축 정렬 상자 모서리 12개를 더한다. 마스트는 `(-.02*L,F+T,0)`에서
`(-.02*L,F+1.8*T,0)`까지다. 합계 **34선분**이다.

항공기·드론은 아래 끝점에 날개폭 `S`를 곱한다. 합계 **8선분**이다.

| 시작 / S | 끝 / S |
|---|---|
| `(.44,0,0)` | `(-.36,0,0)` |
| `(.096,0,0)` | `(-.064,0,.5)` |
| `(.096,0,0)` | `(-.064,0,-.5)` |
| `(-.064,0,.5)` | `(-.016,0,0)` |
| `(-.064,0,-.5)` | `(-.016,0,0)` |
| `(-.288,0,0)` | `(-.36,0,.19)` |
| `(-.288,0,0)` | `(-.36,0,-.19)` |
| `(-.256,0,0)` | `(-.36,.16,0)` |

미사일은 길이 `L`을 곱한다. 동체 `(.5,0,0)`→`(-.5,0,0)`에, `(-.35,0,0)`에서
`(-.5,±.14,0)`, `(-.5,0,±.14)`로 잇는 꼬리 4개를 더해 **5선분**이다.
항공기·드론·미사일의 대체 실루엣은 수평 속력이 0.5m/s보다 크면
`atan2(velocity.z,velocity.x)`, 아니면 접촉 방위를 쓴다. 나머지 종류는 항상 접촉 방위를 쓴다.

SPEC 6장의 특징선 규칙을 구체화하면:

- 셀 크기는 0.01m. 성분별 `sign(v)*floor(abs(v)/0.01+0.5)`로 계산하고 같은 정수 xyz 셀의 첫 원래
  정점을 쓴다. 셀 중심으로 옮기거나 이웃 셀을 검색하지 않는다.
- 병합 후 인덱스가 중복되는 삼각형과 노멀 길이 제곱이 `<1e-12`인 삼각형을 뺀다.
- 외곽 변과 `dot(처음 노멀,다른 노멀)<cos(crease_degrees)`인 변을 남긴다. 등호는 제외한다.
  세 면 이상이 공유하면 나중 노멀 중 하나라도 이 조건을 만족할 때 남긴다.
- 선분의 기하와 중복 개수를 비교한다. 밝기 최솟값은 전체화면 0.18, 탁자 0.15다.
  캐시는 32도와 48도 추출 결과를 섞지 않는다.

섬 등고선은 정상 하나와 각 방향의 주어진 reach 안에 높이 교차점이 있다는 전제다. 분리된 육지나
여러 정상을 일반적으로 처리하지 않는다. 얕은 바다 마칭 스퀘어는 꼭짓점 `(0,0),(1,0),(1,1),(0,1)`과
그 순서의 변을 순회하며 `(a<level)!=(b<level)`을 교차로 본다. 교차점 둘은 한 선분, 네 개는
`[0,1]`, `[2,3]`으로 잇는다. 안장 셀의 모호성을 별도 판정하지 않으므로 같은 결과에는 이 선택이 필요하다.

## 4. 탁자 투영과 조작

기준 평면 위치 `O`, 월드 관측 오프셋 `V`, 기준 방위 `h`, 반지름 `r=.62`, 선택 범위 `R`,
수평 배율 `s=r/R`을 쓴다. 2D 회전은 `(x*cos(a)-z*sin(a), x*sin(a)+z*cos(a))`다.

```text
plan(P) = rotate(P.xz - O - V, -h) * s
height_scale = max(.45/4000, s)
y(P,floor) = floor                                  (P.y < 5)
             min(floor + .04 + P.y*height_scale, 1)  (그 외)
drag_offset = limit_length(start_offset - rotate((at-start_at)/s, h), 30000)
terrain_y = .013 + level*max((.45/4000)*1.3, s)
```

접촉 바닥 높이는 자기 함선 .012, 그 외 .02다. 표시 범위(`length(plan)<=r`)와 선택은 수평 거리로
판정한다. 선택 글자는 기준과의 수평 거리를 km 소수 한 자리로 표시하며 고도는 무시한다.
`pick` 자체는 원판 범위를 검사하지 않으므로 보통 입력 어댑터가 탁자에 맞은 점만 전달한다.

실루엣은 이미 미터 크기이며 fit을 추가 곱한다. `d=max(size,1)`일 때:

| 종류 | fit |
|---|---|
| 자기 함선 | `max(.055/d,s)` |
| 함선 | `max(clamp(size/270*.055,.02,.042)/d,s)` |
| 기함 | 함선 최소 크기에 1.3을 곱한 뒤 `s`와 max |
| 항공기·드론 | `max(.024/d,s)` |
| 미사일 | `max(.016/d,s)` |

`pick(at)`은 자기 함선을 제외하고 거리 `<.035`를 검사하며, 동률이면 먼저 나온 항목을 유지한다.
빈 곳도 선택을 해제하고 `pick` 신호를 낸다. `begin_drag`는 `pan`, 활성 드래그의 `drag_to`도 `pan`을
낸다. `end_drag`는 최대 이동 `<.012`일 때 시작 오프셋을 복원한 뒤 `pick`만 내고, 실제 드래그 종료에는
추가 신호가 없다. `recenter`는 `center`다. `step_range`는 범위 목록 끝에서 제한되어도 `zoom`을 낸다.
`inward`는 zoom에만 의미가 있고 나머지는 false다. 신호의 지점은 탁자 로컬 점을 월드로 바꾼 값이다.

`table_hit`은 월드 광선을 탁자 좌표로 바꾸어 y=.03과 교차시키며 `abs(direction.y)>=.0001`,
`0<t<=4`, 수평 반지름 `<=1.05*r`을 허용한다. 월드 광선은 단위 방향, 탁자는 단위 스케일이어야
t가 미터가 된다. 실패는 없음(Godot은 INF)이며 신호가 없다. 현재 등고선·궤적의 원판 제한은
두 끝점이 모두 안에 있는 선분만 남기며 원주와의 교차점을 계산하지 않는다.

## 5. 시간과 이력 생명주기

전체화면은 활성 상태의 dt만 누적하므로 숨기면 애니메이션 시계가 멈춘다. 탁자는 피드 시간을 쓰고
바닥 깜빡임은 `.85+.15*sin(time*23)`으로 전체화면 팔레트 깜빡임과 다르다. 두 뷰 모두 숨겨졌거나
보는 사람이 없어도 매 update에 항적·탄 궤적을 기록한다. 탁자 재그리기 타이머는 보는 동안만 진행하며
업데이트당 최대 한 번, 재그린 뒤 .15초로 설정한다.

함선·기함·자기 함선 항적과 탄 궤적에 각각 다음 절차를 쓴다.

```text
타이머 초기값 = 0
timer -= dt
if timer <= 0:
    timer = interval             # 항적 .5초, 탄 .08초
    현재 위치를 한 번 추가       # 긴 프레임을 보간하거나 따라잡지 않음
    최근 capacity개 유지         # 항적 60, 탄 40
    이번 목록에 없는 ID 제거
```

첫 업데이트는 dt=0이어도 기록한다. 삭제된 개체의 이력은 다음 기록 시점에 사라지며 별도로
서서히 사라지지 않는다. dt는 0 이상이다. 이력을 비교하려면 최종 피드 시간뿐 아니라 동일한
업데이트 순서를 재생해야 한다.

## 6. 렌더링과 선 덤프 비교

비교 기준은 팔레트의 선형 RGBA, 비조명 정점 색상, 알파를 곱한 더하기 RGB
(`dst + src.rgb*src.a`), 그림자·뒷면 컬링 없음, 불투명 씬 깊이에 대한 깊이 검사와 투명 선의 깊이
쓰기 없음이다. Godot의 unshaded/ADD/ALPHA와 기본 opaque-only depth draw 설정에 대응한다.
선택 거리 글자는 깊이 검사를 건너뛴다. 전체화면은 홀로그램 레이어만 보고 안개·수중 효과를 끈다.

소벨 윤곽선을 켜면(SPEC 8장, 기본값) 전체화면은 달라진다. 불투명한 속 채운 쌍둥이가 깊이를 쓰고,
소벨 패스를 투명 패스 중 가장 먼저 그리며, 전체화면 선은 쌍둥이에 가려지지 않도록 깊이 검사를
건너뛴다. 소벨 윤곽선은 렌더링된 화면에만 있고 선 덤프에는 들어가지 않는다.

비교 시 명목상 1픽셀 선, 고정 뷰포트·화각·노출을 사용하고 자동 노출·모션 블러·시간 지터는 끈다.
현재 런타임의 실제 선 두께·안티앨리어싱은 백엔드 선택이며 픽셀 동일성을 보장하지 않는다.
3D 뷰에 글로를 적용한 뒤 HUD를 그리고, 제공 글로를 비교할 때 블룸을 중복 적용하지 않는다.
GLSL은 계산 방식의 참조이며 대상 엔진에는 렌더 패스·셰이더 연결이 따로 필요하다.

CPU 렌더러는 별도의 3단 가우시안 글로·지수 톤 곡선·고정 난수 디더링·비네팅을 쓴다.
[axes.png](../reference/fixtures/line_dump/axes.png)는 시각 진단 자료이며 런타임 셰이더의 정확한
화면 캡처가 아니다. 기하·색상 벡터를 규범적 비교 기준으로 삼는다.

선 덤프 v1은 다음과 같다.

- UTF-8 JSON 헤더와 리틀 엔디언 IEEE-754 float32 바이너리. `format_version=1`, `byte_order="little"`.
  메타데이터가 없는 기존 파일도 v1로 읽는다.
- `vertices=N`은 0 이상 짝수 정수다. 바이너리는 정확히 `28*N`바이트: `3*N` 위치 실수 전체 다음에
  `4*N` RGBA 실수 전체를 쓴다. 교차 저장하거나 패딩하지 않는다.
- 위치와 카메라는 같은 공통 좌표계다. 전체화면은 월드, 탁자는 탁자 로컬이다. 이 카메라 형식에서
  탁자 변환은 단위 스케일인 강체 변환이어야 한다.
- `basis=[right.xyz,up.xyz,back.xyz]`이며 각 축은 단위·직교·오른손이다. 카메라는 -Z를 본다.
  축을 **행**으로 한 3×3 행렬 `B`에 대해 열벡터는 `camera_point=B*(point-origin)`, 행벡터 배열은
  `(points-origin) @ B.T`다. 엔진 행렬 메모리를 그대로 저장한다는 뜻이 아니다.
- `fov`는 세로 화각의 도 단위, `near>0`, 모든 수는 유한하다. `f=1/tan(fov*pi/360)`,
  `depth=-camera.z`, `x_pixel=(camera.x*f/(width/height)/depth*.5+.5)*width`,
  `y_pixel=(.5-camera.y*f/depth*.5)*height`다. 가로 화각은 출력 전에 변환한다.

v1은 중심이 대칭인 원근 카메라를 나타내며 직교·비대칭·XR 투영을 나타내지 않는다. 현재 Godot
출력기는 `camera.fov`를 그대로 읽으므로 `KEEP_HEIGHT`, h/v 오프셋 0, 카메라 단위 스케일로 쓴다.
다른 어댑터는 투영을 v1 관례로 바꿔 출력한다.
[Godot Camera3D 화각 계약](https://docs.godotengine.org/en/stable/classes/class_camera3d.html#class-camera3d-property-fov)을 참고한다.

고정 axes 예제는 회전·이동한 카메라를 사용해 전치·부호 오류를 드러낸다. 대상 출력기는 예제의
카메라 점에서 `origin + right*cx + up*cy + back*cz`로 월드 끝점을 복원하고 같은 순서로 색상을 출력한다.

## 7. 검증 실행과 범위

저장소 루트에서 Python 3.10 이상으로 실행한다.

```bash
python -m pip install -r reference/python/requirements.txt
python reference/python/holo_edges.py --self-test
python reference/python/holo_contours.py --self-test
python reference/python/verify_porting.py
python reference/python/verify_porting.py --snapshot reference/fixtures/snapshot.json
python reference/python/verify_porting.py --dump reference/fixtures/line_dump/axes.json
python reference/python/holo_render.py reference/fixtures/line_dump out/verification --width 320 --height 180
```

`verify_porting.py`는 Godot 없이 실행된다. [cases.json](../reference/fixtures/cases.json)은 평가 대상
함수로 실행 중 생성하지 않은 고정 기대 결과를 보관한다. 좌표·방위, 반올림 경계, 정육면체 변 집합,
빈 메시·퇴화 삼각형, 실루엣 개수·경계, 5m 분기·고도 상한이 있는 헤드업 투영, 선택·드래그,
원뿔·얕은 바다선, 카메라·색상·픽셀 벡터를 포함한다. 기본 절대 오차는 `1e-5`, 상대 오차는 0이며
등고선에는 별도 오차를 쓴다. 대상이 출력한 진단 덤프의 RGBA는 채널마다 절대 오차 `1/255`를 허용한다.
Godot ImmediateMesh가 float32 덤프 이전에 정점 색상을 8비트 채널로 양자화하기 때문이다.
카메라·픽셀 벡터와 저장된 float32 예제 자체의 색상 검사는 계속 `1e-5`다.
특징선 순서·방향은 무시하되 중복 개수는 보존한다. 잘못된 스냅샷,
ID·인덱스 참조, 잘리거나 형식이 틀린 덤프를 거부하는 검사도 있다.

실제 Godot 코드는 **4.7.1**로 검사한다. 이 Windows 작업 공간의 명령은 다음과 같으며,
런타임·캐시·로그는 모두 프로젝트 내부에 둔다.

```powershell
$project = (Resolve-Path ./godot).Path
$runtime = Join-Path $project '.runtime'
New-Item -ItemType Directory -Force -Path "$runtime/appdata", "$runtime/localappdata", "$runtime/logs" | Out-Null
$env:APPDATA = "$runtime/appdata"
$env:LOCALAPPDATA = "$runtime/localappdata"
& 'C:\Users\Choi\Downloads\Godot_v4.7.1-stable_win64.exe\Godot_v4.7.1-stable_win64_console.exe' --headless --path $project --log-file "$runtime/logs/verify-porting.log" --script res://tools/verify_porting.gd
python reference/python/verify_porting.py --dump out/verification/godot_axes.json
```

다른 컴퓨터에서는 설치된 Godot 4.7.1 콘솔 실행 파일로 바꾸고, 항상 `--headless --path`로
`project.godot`을 직접 포함하는 폴더를 지정한다. 퇴역한 Godot 4.6.1로 대체하지 않는다.
GDScript 검사는 같은 데이터로 기존 탁자·실루엣·특징선·등고선을 시험하며, 이력 생명주기·조작 신호·
재질 깊이 설정·실제 덤프 출력도 확인한다. 생성한 axes 덤프는 Python에서 독립적으로 검사한다.
실패하면 종료 코드가 0이 아니므로, 출력 파일 존재 여부가 아니라 프로세스 종료 코드를 확인한다.

검사 범위는 나열한 계약 동작이며 모든 접촉 종류나 전체 씬은 아니다. 대상 엔진의 GPU 패스,
스킨·애니메이션 메시, 전장 전체의 결정성, 대규모 성능, 픽셀 동일성을 인증하지 않는다.
기존 `docs/preview/`는 외형 참고다. 이식을 검수할 때는 같은 입력·업데이트 순서를 재생해 기하를
먼저 대조하고, 위 렌더링 기준과 고정 카메라·노출로 두 뷰의 화면을 확인한다.
