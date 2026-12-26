"""Touch and phone navigation through synthetic jaw records on a disposable paired screen."""

from acceptance import ack, login, wait
from hall import guest
from hall_layout import tap
from support import Lab

CHIN = "genioplasty"
ORTHO = "orthognathic"


def home_chin(page):
    page.locator(".gx-scale input").press("End")
    page.wait_for_selector('.gx-scene[data-region="chin"]')
    return page.locator(".gx-path strong").all_text_contents()


def touch_paths(lab, errors):
    page = lab.browser.new_page(has_touch=True, viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(10000)
    scripts = []
    page.on("response", lambda r: scripts.append((r.url.rsplit("/", 1)[-1], r.status))
            if r.request.resource_type == "script" else None)
    page.on("requestfailed", lambda r: scripts.append((r.url.rsplit("/", 1)[-1], r.failure))
            if r.resource_type == "script" else None)
    response = page.goto(lab.url + "/assets/hall/index.html")
    # All scripts that build the home page are deferred and run before load.
    assert response.ok and not errors and page.locator('[data-g="projects"]').count(), (
        response.status, scripts, errors,
    )
    tap(page, "projects", "filter:jaw", "jawGroup:" + CHIN)
    for _ in range(3):
        tap(page, "faceMap", "angle:1", "directory")
        assert page.locator(".g-jaw-groups [aria-pressed=true]").inner_text() == "颏成型"
    tap(page, "detail:3", "related:cases:0", "related:projects:3")
    assert page.locator(".g-detail h1").inner_text() == "颏成型与颏部形态"
    tap(page, "back", "back", "back", "back")
    assert page.locator(".gx-scene").is_visible()
    assert home_chin(page)[1] == "颏成型与颏部形态"
    page.locator(".gx-path").nth(1).tap()
    tap(page, "directory", "back")
    assert page.locator(".gx-scene").get_attribute("data-region") == "chin"
    page.locator(".gx-path").first.tap()
    tap(page, "related:projects:3")
    assert page.locator(".g-detail h1").inner_text() == "颏成型与颏部形态"
    page.close()
    print("Touch links, repeated list/map transitions and return to the home portrait PASS")


def guide(lab, phone, kind, group, expected):
    phone.locator('[data-action="guide"]').click()
    form = phone.locator(".he-guide")
    form.locator("[name=kind]").select_option(kind)
    form.locator("[name=dept]").select_option("jaw")
    form.locator("[name=jaw_group]").select_option(group)
    with phone.expect_response(lab.url + "/api/control") as result:
        form.locator("[data-guide]").filter(has_text=expected).click()
    assert result.value.ok and result.value.request.post_data_json.get("jaw_group") == group
    phone.wait_for_selector("dialog", state="hidden")
    # The same detail may already be on screen. Wait for this cue to land
    # before clicking links, otherwise it can replace the next page mid-tap.
    assert ack(lab, result.value.json()["version"])["hall"] == kind
    lab.tv.locator(".g-detail h1").filter(has_text=expected).wait_for()


def phone_paths(lab, phone):
    tv = lab.tv
    # The group must belong to this particular card, not merely its department.
    initial = lab.get("status")["state"]["version"]
    cue = dict(action="exhibit", target="projects", revision=lab.get("guide")["revision"])
    for bad in (dict(detail=0, jaw_group=CHIN), dict(detail=3, jaw_group=ORTHO),
                dict(jaw_group=CHIN), dict(detail=3, jaw_group="unknown")):
        assert lab.admin.post("/api/control", data=dict(cue, **bad)).status == 400
    assert lab.get("status")["state"]["version"] == initial
    # Fresh mount, then an in-session navigation to a case shared by two groups.
    guide(lab, phone, "projects", CHIN, "颏成型与颏部形态")
    guest(tv, "related:cases:0", "related:projects:3")
    assert tv.locator(".g-detail h1").inner_text() == "颏成型与颏部形态"
    for group, title in ((ORTHO, "正颌与面部比例"), (CHIN, "颏成型与颏部形态")):
        guide(lab, phone, "cases", group, "侧面的起伏")
        tv.locator('[data-g^="related:projects:"]').click()
        assert tv.locator(".g-detail h1").inner_text() == title
        guest(tv, "back", "back")
        assert tv.locator(f'[data-g="jawGroup:{group}"]').get_attribute("aria-pressed") == "true"
    guest(tv, "finish")
    print("Phone selection, shared-case round trips and filtered Back destination PASS")


def publish(lab, cards):
    original = lab.get("hall")
    config = dict(original["live"], camera=0, enabled=1, cards=cards, samples=["hospital", "doctors"])
    lab.post("hall", dict(edit=original["edit"], config=config, action="publish", approved=True))
    ack(lab, lab.get("status")["state"]["version"])
    lab.tv.locator("#touchEntry").click()


def published_paths(lab, phone):
    def card(ref, kind, title, *groups, **extra):
        return dict(
            ref=ref,
            kind=kind,
            department="jaw",
            jaw_groups=list(groups),
            title=title,
            subtitle="虚构测试",
            body="分类导航示例",
            media=[dict(id=1 + ref % 4)],
            **extra,
        )

    cards = [
        card(1, "projects", "示意正颌项目", ORTHO, regions=["jaw", "chin"]),
        card(2, "projects", "示意颏成型项目", CHIN, regions=["chin"]),
        card(3, "cases", "示意正颌案例", ORTHO),
        card(4, "cases", "共用案例", ORTHO, CHIN, related=[1, 2]),
        card(5, "doctors", "示意正颌医生", ORTHO),
        card(6, "doctors", "示意颏成型医生", CHIN),
    ]
    tv = lab.tv
    publish(lab, cards)
    invalid = dict(action="exhibit", target="doctors", detail=0, jaw_group=CHIN,
                   revision=lab.get("guide")["revision"])
    assert lab.admin.post("/api/control", data=invalid).status == 400
    assert home_chin(tv) == ["共用案例", "示意颏成型项目", "示意颏成型医生"]
    tv.locator(".gx-path").first.click()
    guest(tv, "linked:projects")
    assert tv.locator(".g-detail h1").inner_text() == "示意颏成型项目"
    guide(lab, phone, "projects", CHIN, "示意颏成型项目")
    guest(tv, "linked:cases", "linked:projects")
    assert tv.locator(".g-detail h1").inner_text() == "示意颏成型项目"
    guest(tv, "finish")
    # An explicit hospital link outranks automatic suggestions. Without one,
    # never fill a published project's missing doctor with a virtual person.
    cards[1]["related"] = [5]
    publish(lab, cards)
    assert home_chin(tv)[2] == "示意正颌医生"
    guest(tv, "finish")
    cards[1]["related"] = []
    publish(lab, cards[:-1])
    assert home_chin(tv)[2] == "医生团队"
    assert tv.locator(".gx-path").last.get_attribute("data-g") == "section:doctors"
    guest(tv, "finish")
    print("Published jaw groups, explicit associations and no synthetic doctor substitution PASS")


def fallback_controls(lab, phone):
    def broken(route):
        route.fulfill(content_type="image/jpeg", body=b"invalid")

    lab.tv.route("**/media/**", broken)
    try:
        assert ack(lab, lab.post("control", dict(action="auto"))["version"])["fallback"]
        phone.locator(".he-summary p").filter(has_text="保底").wait_for()
        assert not phone.locator(".he-routes,[data-action=guide]").count()
    finally:
        lab.tv.unroute("**/media/**", broken)
    lab.post("control", dict(action="auto"))
    wait(lambda: phone.locator("[data-action=guide]").is_visible())
    print("Mobile guide hidden during local playback fallback, restored after recovery PASS")


if __name__ == "__main__":
    lab = Lab(8813)
    try:
        errors = []
        lab.tv.on("pageerror", lambda exc: errors.append(str(exc)))
        lab.tv.set_default_timeout(7000)
        touch_paths(lab, errors)
        phone = login(lab, mobile=True)
        phone.on("pageerror", lambda exc: errors.append(str(exc)))
        phone.set_default_timeout(7000)
        phone_paths(lab, phone)
        published_paths(lab, phone)
        fallback_controls(lab, phone)
        assert not errors, errors
    finally:
        lab.close()
