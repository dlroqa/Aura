"""M1-9 diagnostic build (S11-4, KI-032): static guards on the Xcode project, schemes and sources.

The iOS workflow proves the binary side (marker absent from the Release archive and the normal Debug
build, present in a Diagnostic build). These checks run on every CI job and fail fast if the switch
could reach a Release, test or archive build.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
IOS = ROOT / "apps" / "mobile" / "ios" / "App"
PBXPROJ = IOS / "App.xcodeproj" / "project.pbxproj"
SCHEMES = IOS / "App.xcodeproj" / "xcshareddata" / "xcschemes"
FLAG = "AURA_DIAGNOSTIC_NO_LOCK_CANCEL"
APP_TARGET_LIST = 'Build configuration list for PBXNativeTarget "App"'


def _configurations() -> dict[str, tuple[str, str]]:
    """Configuration id → (name, build settings block)."""
    text = PBXPROJ.read_text()
    found = re.findall(
        r"\t\t([0-9A-F]{24}) /\* \w+ \*/ = \{\n\t\t\tisa = XCBuildConfiguration;\n(.*?)\n\t\t\tname = (\w+);",
        text,
        re.S,
    )
    return {cid: (name, block) for cid, block, name in found}


def _list_members(title: str) -> list[str]:
    text = PBXPROJ.read_text()
    m = re.search(re.escape(title) + r" \*/ = \{.*?buildConfigurations = \((.*?)\);", text, re.S)
    assert m is not None, title
    return re.findall(r"([0-9A-F]{24}) /\*", m[1])


def test_flag_is_set_only_in_the_app_targets_diagnostic_configuration() -> None:
    configurations = _configurations()
    with_flag = [cid for cid, (_, block) in configurations.items() if FLAG in block]
    assert len(with_flag) == 1
    (cid,) = with_flag
    assert configurations[cid][0] == "Diagnostic"
    assert cid in _list_members(APP_TARGET_LIST)
    assert PBXPROJ.read_text().count(FLAG) == 1  # nowhere else (no OTHER_SWIFT_FLAGS -D, no Release)
    for name, block in configurations.values():
        if name in ("Debug", "Release"):
            assert FLAG not in block


def test_every_configuration_list_has_debug_release_and_diagnostic() -> None:
    configurations = _configurations()
    text = PBXPROJ.read_text()
    titles = re.findall(r"/\* (Build configuration list for \w+ \"[^\"]+\") \*/ = \{", text)
    assert len(titles) == 5
    for title in titles:
        names = sorted(configurations[cid][0] for cid in _list_members(title))
        assert names == ["Debug", "Diagnostic", "Release"], title


def test_no_scheme_archives_or_profiles_anything_but_release() -> None:
    schemes = sorted(SCHEMES.glob("*.xcscheme"))
    assert {s.name for s in schemes} == {"App.xcscheme", "App-Diagnostic.xcscheme"}
    for scheme in schemes:
        text = scheme.read_text()
        assert re.search(r'<ArchiveAction\s+buildConfiguration = "Release"', text), scheme.name
        assert re.search(r'<ProfileAction\s+buildConfiguration = "Release"', text), scheme.name
        assert re.search(r'<TestAction\s+buildConfiguration = "Debug"', text), scheme.name
    app = (SCHEMES / "App.xcscheme").read_text()
    assert re.search(r'<LaunchAction\s+buildConfiguration = "Debug"', app)
    assert "Diagnostic" not in app
    diagnostic = (SCHEMES / "App-Diagnostic.xcscheme").read_text()
    assert re.search(r'<LaunchAction\s+buildConfiguration = "Diagnostic"', diagnostic)
    assert "<TestableReference" not in diagnostic  # no test bundle is ever built with the switch


def test_workflows_archive_and_upload_only_the_release_configuration_of_scheme_app() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ios.yml").read_text()
    archives = re.findall(r"xcodebuild archive (.*?)\\\n(.*?)\n", workflow)
    assert len(archives) == 2  # the CI archive and the owner-authorised TestFlight archive
    for line, _ in archives:
        assert "-scheme App -configuration Release" in line
    assert "App-Diagnostic" in workflow  # the positive-control build exists
    assert workflow.count("-scheme App-Diagnostic -configuration Diagnostic") == 1
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        if path.name != "ios.yml":
            assert FLAG not in path.read_text(), path.name


def test_swift_mentions_the_flag_only_in_compilation_conditions() -> None:
    sources = [p for p in IOS.rglob("*.swift") if "CapApp-SPM" not in p.parts]
    mentioning = []
    for path in sources:
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if not re.search(FLAG + r"\b", stripped) or stripped.startswith("//"):
                continue  # the marker string AURA_…_CANCEL_BUILD lives inside the conditional file
            assert stripped == f"#if {FLAG}", f"{path.name}: {stripped}"
            mentioning.append(path.name)
    assert set(mentioning) == {
        "AuraDiagnosticBuild.swift",
        "AuraProofs.swift",
        "AuraConversationPlugin.swift",
        "App.swift",
    }
    tests = [p for p in sources if "AppTests" in p.parts or "AppUITests" in p.parts]
    assert not [p.name for p in tests if FLAG in p.read_text()]


def test_diagnostic_file_is_entirely_conditional() -> None:
    lines = (IOS / "App" / "Aura" / "Security" / "AuraDiagnosticBuild.swift").read_text().splitlines()
    code = [line for line in lines if line.strip() and not line.strip().startswith("//")]
    assert code[0] == f"#if {FLAG}" and code[-1] == "#endif"
    assert sum(line.startswith("#if") for line in code) == 1  # one block, nothing outside it
