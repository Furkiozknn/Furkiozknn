"""Daily check of the public game showcase. Standard library only.

The game lists are read from README.md, so the README stays the single source:
every https://furkiozknn.github.io/<game>/ link is a game with its own repository,
every https://furkiozknn.itch.io/<game> link is a game page on itch.io.
It checks what a visitor would hit:

- the account's public repositories are exactly the games with a repository plus
  this profile (nothing else public),
- each game repository has a description and its play page answers HTTP 200,
- each itch.io page listed in the README is not gone (HTTP 404),
- this repository's project-meta.json parses, "tests" is an object or null, and
  ci.workflows matches the workflow files in the repo.

Prints a Markdown report; exits 1 when there is any finding.
Usage: python3 denetim/denetle.py   (GITHUB_TOKEN optional, raises the API limit)
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

OWNER = "Furkiozknn"
PAGES = "https://furkiozknn.github.io/"
ITCH = "https://furkiozknn.itch.io/"
FIXED = ["Furkiozknn"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get(url, api=False):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-check"})
    if api:
        req.add_header("Accept", "application/vnd.github+json")
        tok = os.environ.get("GITHUB_TOKEN")
        if tok:
            req.add_header("Authorization", "Bearer " + tok)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:  # network error: report, don't crash
        return 0, str(e).encode()


def api(path):
    st, body = get("https://api.github.com/" + path, api=True)
    return json.loads(body) if st == 200 else None


def readme():
    return open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()


def games_from_readme(text):
    return sorted(set(re.findall(r"https://furkiozknn\.github\.io/([a-z0-9-]+)/", text)))


def itch_pages_from_readme(text):
    return sorted(set(re.findall(r"https://furkiozknn\.itch\.io/([a-z0-9-]+)", text)))


def main():
    text = readme()
    games = games_from_readme(text)
    itch = itch_pages_from_readme(text)
    expected = set(games) | set(FIXED)
    found = []
    unchecked = []

    repos = api(f"users/{OWNER}/repos?type=owner&per_page=100")
    if repos is None:
        found.append("the GitHub API did not list the account's repositories")
        repos = []
    public = {r["name"]: r for r in repos if not r.get("private")}
    for name in sorted(set(public) - expected):
        found.append(f"`{name}` is public but is not a game in README.md or the profile")
    for name in sorted(expected - set(public)):
        found.append(f"`{name}` is listed but is not a public repository")

    for name in games:
        if name in public and not public[name].get("description"):
            found.append(f"`{name}`: no description")
        home = f"{PAGES}{name}/"
        st, _ = get(home)
        if st != 200:
            found.append(f"`{name}`: play page {home} answers {st}")

    # itch.io may refuse or throttle a CI runner; only a page that is gone is a finding.
    for name in itch:
        st, _ = get(ITCH + name)
        if st == 404:
            found.append(f"`{name}`: itch.io page {ITCH}{name} answers 404")
        elif st != 200:
            unchecked.append(f"{name} ({st})")

    for name in FIXED:
        if name not in public:
            continue
        r = public[name]
        st, body = get(f"https://raw.githubusercontent.com/{OWNER}/{name}/{r['default_branch']}/project-meta.json")
        if st != 200:
            found.append(f"`{name}`: project-meta.json answers {st}")
            continue
        try:
            meta = json.loads(body)
        except ValueError as e:
            found.append(f"`{name}`: project-meta.json does not parse ({e})")
            continue
        tests = meta.get("tests")
        if tests is not None and not isinstance(tests, dict):
            found.append(f"`{name}`: project-meta.json `tests` is a {type(tests).__name__}, expected an object or null")
        listed = sorted((meta.get("ci") or {}).get("workflows") or [])
        wf = api(f"repos/{OWNER}/{name}/contents/.github/workflows")
        actual = sorted(f["name"] for f in wf if f["name"].endswith((".yml", ".yaml"))) if isinstance(wf, list) else []
        if listed != actual:
            found.append(f"`{name}`: ci.workflows in project-meta.json is {listed}, the repo has {actual}")

    print(f"### Showcase check\n\n{len(games)} games with a repository and {len(itch)} itch.io pages from README.md, "
          f"{len(expected)} repositories expected public.\n")
    if unchecked:
        print("itch.io pages that could not be checked: " + ", ".join(unchecked) + "\n")
    if found:
        print(f"**{len(found)} finding(s):**\n")
        for f in found:
            print("- " + f)
        return 1
    print("No findings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
