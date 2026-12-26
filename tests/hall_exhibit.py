"""Edge touch and mouse coverage for the public exhibition. Synthetic content only."""

from playwright.sync_api import sync_playwright

from hall_layout import drag, tap, variant
from support import EDGE


def center(locator):
    rect = locator.bounding_box()
    return (rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)


def optics(browser):
    page, errors = variant(browser, (1920, 1080))
    page.emulate_media(reduced_motion="no-preference")
    dots = page.locator(".gx-dot").all()
    assert len(dots) == 7
    page.mouse.move(*center(dots[5]))
    page.mouse.down()
    projects = set()
    doctors = set()
    for i, area in enumerate(("brow", "eyes", "nose", "cheek", "skin", "jaw", "chin")):
        page.mouse.move(*center(dots[i]), steps=4)
        assert page.locator(".gx-tracking").get_attribute("data-region") == area
        paths = page.locator(".gx-path strong").all_text_contents()
        assert len(paths) == 3
        projects.add(paths[1])
        doctors.add(paths[2])
    assert len(projects) == 7 and len(doctors) == 4
    page.wait_for_selector(".gx-thread path[d]", state="attached")
    page.mouse.up()
    assert not page.locator(".gx-tracking").count()
    before = page.locator(".gx-glass img").evaluate("e=>e.width")
    drag(
        page,
        ".gx-scene",
        [
            [(0.63, 0.38), (0.69, 0.38)],
            [(0.6, 0.38), (0.72, 0.38)],
            [(0.58, 0.38), (0.75, 0.38)],
        ],
    )
    assert page.locator(".gx-glass img").evaluate("e=>e.width") > before * 1.25
    page.locator(".gx-scale input").focus()
    page.keyboard.press("End")
    assert page.locator(".gx-scene").get_attribute("data-region") == "chin"
    page.locator(".gx-path").nth(1).tap()
    assert "颏部" in page.locator(".g-map h1").inner_text()
    page.mouse.move(*center(page.locator(".g-beacon[data-g='spot:chin']")))
    page.mouse.down()
    page.mouse.move(*center(page.locator(".g-beacon[data-g='spot:eyes']")), steps=5)
    assert "眼周" in page.locator(".g-map h1").inner_text()
    page.mouse.up()
    tap(page, "back")
    assert page.locator(".gx-scene").get_attribute("data-region") == "chin"
    page.locator(".gx-path").last.tap()
    assert "颌面外科医生" in page.locator(".g-detail h1").inner_text()
    tap(page, "back", "chapter:1")
    page.wait_for_selector(".gx-orb canvas[data-renderer]")
    initial = page.locator(".gx-yaw output").inner_text()
    drag(page, ".gx-orb canvas", [[(0.22, 0.56)], [(0.4, 0.55)], [(0.58, 0.55)]])
    assert page.locator(".gx-yaw output").inner_text() != initial
    page.locator(".gx-yaw input").focus()
    page.keyboard.press("Home")
    page.wait_for_function("document.querySelector('.gx-yaw output').value === '-180°'")
    tap(page, "chapter:2", "hospital")
    drag(page, ".g-story", [[(0.8, 0.43)], [(0.68, 0.42)], [(0.32, 0.42)]])
    assert page.locator(".g-story h1").inner_text() == "医院沿革"
    assert not errors, errors
    page.close()
    print(
        "Seven positions, live cases and doctors, pinch, map, inertial model and story PASS"
    )


def lens(page, selector):
    first = page.locator(selector + " .g-frame").first
    page.mouse.move(*center(first))
    page.mouse.down()
    x, y = center(first)
    page.mouse.move(x + 19, y - 15)
    page.wait_for_selector(".gx-magnifying")
    transforms = page.locator(selector + " .g-frame .g-photo").evaluate_all(
        "els=>els.map(e=>getComputedStyle(e).transform)"
    )
    assert (
        len(transforms) == 2
        and transforms[0] == transforms[1]
        and transforms[0] != "none"
    )
    assert page.locator(".gx-target:visible").count() == 2
    page.mouse.up()
    assert not page.locator(".gx-magnifying").count()


def compare(browser):
    page, errors = variant(browser)
    for kind in ("cases", "doctors"):
        tap(page, kind)
        drag(
            page, ".g-card:first-child", [[(0.5, 0.28)], [(0.52, 0.39)], [(0.51, 0.72)]]
        )
        assert page.locator(".gx-selection").count() == 1
        page.mouse.move(*center(page.locator(".g-card").nth(1)))
        page.mouse.down()
        page.wait_for_selector(".g-duo")
        page.mouse.up()
        lens(page, ".g-duo")
        tap(page, "saveCard:1")
        assert page.locator(".g-ask em").inner_text() == "1"
        tap(page, "direct:" + kind + ":0")
        if kind == "cases":
            lens(page, ".g-pair")
        tap(page, "back", "back", "pick:")
        assert not page.locator(".gx-selection").count()
        tap(page, "finish")
        assert not page.locator(".g-ask em").count()
    assert not errors, errors
    page.close()
    print("Touch pull, long press, paired zoom, bookmarks, return and reset PASS")


def jaw_groups(browser):
    page, errors = variant(browser)
    tap(page, "projects", "filter:jaw")
    tabs = page.locator(".g-jaw-groups button")
    assert tabs.all_text_contents() == ["全部", "正颌", "颌面", "颏成型"]
    titles = page.locator(".g-project strong")
    assert titles.count() == 4
    for width, height in ((320, 568), (390, 844), (1080, 1920), (1440, 900), (3840, 2160)):
        page.set_viewport_size(dict(width=width, height=height))
        for tab in tabs.all():
            box = tab.bounding_box()
            assert box["height"] >= 44 and 0 <= box["x"] < box["x"] + box["width"] <= width
        tap(page, "jawGroup:orthognathic")
        assert titles.all_text_contents() == ["正颌与面部比例"]
        tap(page, "jawGroup:maxillofacial")
        assert titles.all_text_contents() == ["下颌角与下颌缘", "颧骨与颧弓"]
        tap(page, "jawGroup:genioplasty")
        assert titles.all_text_contents() == ["颏成型与颏部形态"]
        assert page.locator(".g-project").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    tap(page, "faceMap")
    assert titles.all_text_contents() == ["颏成型与颏部形态"]
    tap(page, "directory", "detail:3", "related:cases:0")
    assert page.locator(".g-detail h1").inner_text() == "侧面的起伏"
    assert not page.locator(".g-next").count()
    tap(page, "department:doctors")
    assert page.locator(".g-jaw-groups [aria-pressed=true]").inner_text() == "颏成型"
    assert page.locator(".g-card h2").all_text_contents() == ["颌面外科医生"]
    tap(page, "filter:skin")
    assert not tabs.count() and page.locator(".g-card h2").inner_text() == "皮肤科医生"
    tap(page, "cases", "filter:jaw", "jawGroup:maxillofacial")
    assert page.locator(".g-card h2").all_text_contents() == ["耳下的转折"]
    tap(page, "detail:1", "back")
    assert page.locator(".g-jaw-groups [aria-pressed=true]").inner_text() == "颌面"
    tap(page, "jawGroup:")
    assert page.locator(".g-card").count() == 2
    assert not errors, errors
    page.close()
    print("Jaw group tabs, filtered map, cases, doctors and return on five viewports PASS")


if __name__ == "__main__":
    with sync_playwright() as pw:
        app = pw.chromium.launch(
            executable_path=EDGE, args=["--disable-webgl"], headless=True
        )
        optics(app)
        compare(app)
        jaw_groups(app)
        app.close()
