import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from tests.conftest import sql
from tests.test_admin import admin

SAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "versions_sample.json")


def sample(**changes):
    with open(SAMPLE, encoding="utf-8") as f:
        d = json.load(f)
    d["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    for part, values in changes.items():
        if isinstance(values, dict):
            d[part] = {**d[part], **values}
        else:
            d[part] = values
    return d


@pytest.fixture
def versions_file(app, tmp_path, monkeypatch):
    path = tmp_path / "versions.json"
    monkeypatch.setitem(app.config["MC"], "VERSIONS_FILE", str(path))

    def write(d):
        path.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")
    return write


def test_only_the_admin_sees_it(make_browser, versions_file):
    versions_file(sample())
    a = admin(make_browser)
    page = a.get("/admin/versions").get_data(as_text=True)
    assert 'href="/admin/versions"' in page and "aria-current" in page
    a.post("/admin/approvers", {"email": "appr@example.invalid"})
    appr = make_browser()
    appr.login(sub="appr", email="appr@example.invalid", name="Approver")
    assert appr.get("/admin/versions").status_code == 404
    assert 'href="/admin/versions"' not in appr.get("/admin/requests").get_data(as_text=True)
    assert make_browser().get("/admin/versions").status_code == 302


def test_no_file_yet(make_browser, versions_file):
    a = admin(make_browser)
    page = a.get("/admin/versions").get_data(as_text=True)          # nothing written: the folder is still empty
    assert "data-versions-empty" in page
    versions_file("{not json")
    assert "data-versions-empty" in a.get("/admin/versions").get_data(as_text=True)
    versions_file("[1, 2]")
    assert "data-versions-empty" in a.get("/admin/versions").get_data(as_text=True)


def test_everything_supported(make_browser, versions_file):
    versions_file(sample())
    sql("INSERT INTO worlds (name, status, version, players) VALUES ('skyblock', 'asleep', '26.3', 0) "
        "ON CONFLICT (name) DO UPDATE SET version = excluded.version")
    page = admin(make_browser).get("/admin/versions").get_data(as_text=True)
    assert 'data-status="java-ok"' in page and "ViaVersion 5.13.0 accepts it" in page
    assert "clients 1.8 to 26.4" in page
    assert 'data-status="bedrock-ok"' in page and "as a hotfix of the versions it lists (26.40 to 26.70)" in page
    assert "newer than the pinned 1326" in page
    assert "26.4.1-rc-3" in page and "ALPHA" in page                 # snapshot, newest Paper and its channel
    assert "data-versions-stale" not in page and "NOT supported" not in page
    sky = page.split('data-world="skyblock"')[1].split("</tr>")[0]
    assert "Pinned" in sky and "BentoBox" in sky and "26.3" in sky and "Differs" not in sky
    tbilisi = page.split('data-world="tbilisi"')[1].split("</tr>")[0]
    assert "Latest stable" in tbilisi and "Differs from the channel" in tbilisi      # pinned in compose.yml for now
    assert "Differs" not in page.split('data-world="beirut"')[1].split("</tr>")[0]


def test_java_release_not_supported_yet(make_browser, versions_file):
    # 08/12: Minecraft 26.4 is out, the pinned ViaVersion stops at 26.3 and no release accepts 26.4 yet
    d = sample(viaversion={"version": "5.12.1", "clients": ["1.8", "26.3"], "release_supported": False,
                           "fix": None, "since": "2026-12-08T10:23:00+00:00"},
               mojang={"release_time": "2026-12-08T09:55:40+00:00"})
    versions_file(d)
    a = admin(make_browser)
    page = a.get("/admin/versions").get_data(as_text=True)
    assert 'data-status="java-ko"' in page and "NOT supported yet" in page
    assert "ViaVersion 5.12.1 does not accept it yet, since 08/12/2026" in page
    assert "players on 26.4 cannot join" in page and "No ViaVersion release accepts 26.4 yet" in page
    # 11/12: ViaVersion 5.13.0 accepts it, the pin is still the old one
    d["viaversion"]["fix"] = "5.13.0"
    versions_file(d)
    page = a.get("/admin/versions").get_data(as_text=True)
    assert "ViaVersion 5.13.0 accepts 26.4: update the pin" in page


def test_bedrock_states(make_browser, versions_file):
    a = admin(make_browser)
    versions_file(sample(bedrock={"release": "26.80"},
                         geyser={"release_supported": False, "release_match": "none",
                                 "since": "2026-12-20T08:00:00+00:00"}))
    page = a.get("/admin/versions").get_data(as_text=True)
    assert 'data-status="bedrock-ko"' in page and "Bedrock 26.80: Geyser 2.12.2 (build 1326) does not accept it yet" \
        in page and "since 20/12/2026" in page
    versions_file(sample(geyser={"installed_here": False, "bedrock": None, "release_supported": None,
                                 "release_match": None}))
    page = a.get("/admin/versions").get_data(as_text=True)
    assert 'data-status="bedrock-unknown"' in page and "The Geyser jar is not on this machine" in page
    versions_file(sample(geyser={"enabled": False}, viaversion={"enabled": False}))
    page = a.get("/admin/versions").get_data(as_text=True)
    assert 'data-status="bedrock-off"' in page and 'data-status="java-off"' in page


def test_stale_data_and_errors(make_browser, versions_file):
    d = sample(errors=["geyser: URLError"])
    d["mojang"], d["paper"] = {}, {}                                # Mojang and PaperMC did not answer
    d["generated_at"] = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
    versions_file(d)
    page = admin(make_browser).get("/admin/versions").get_data(as_text=True)
    assert "data-versions-stale" in page and "geyser: URLError" in page
    assert 'data-status="java-unknown"' in page                     # no Mojang data: not a false "supported"


def test_italian(make_browser, versions_file):
    versions_file(sample(viaversion={"release_supported": False, "fix": "5.13.0"}))
    a = admin(make_browser)
    a.get("/lang/it")
    page = a.get("/admin/versions").get_data(as_text=True)
    assert "Versioni" in page and "NON ancora supportata" in page and "Ultima stabile" in page


def test_sample_matches_the_generator_shape():
    d = sample()
    for key in ("generated_at", "machine", "errors", "mojang", "bedrock", "paper", "viaversion", "geyser", "worlds"):
        assert key in d
    assert {w["name"] for w in d["worlds"]} == {"sbambapuncs", "val-di-susa", "beirut", "vecchia-lobby",
                                               "raoul-server", "small-pps", "skyblock", "tbilisi"}
