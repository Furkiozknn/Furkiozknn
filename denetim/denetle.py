"""Daily check of the public game showcase. Standard library only.

The game list is read from README.md (every https://furkiozknn.github.io/<game>/ link),
so the README stays the single source. For the 21 games, the hub, this profile and
social-videos it checks what a visitor would hit:

- the account's public repositories are exactly these 24 (nothing else public),
- each game repo has a description, topics and homepage https://furkiozknn.github.io/<game>/,
- each game's play page and banner.svg answer HTTP 200,
- each repo's project-meta.json parses, "tests" is an object or null, and ci.workflows
  matches the workflow files in the repo.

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
HUB = "https://furkiozknn.github.io/"
FIXED = ["Furkiozknn", "Furkiozknn.github.io", "social-videos"]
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


def games_from_readme():
    text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    return sorted(set(re.findall(r"https://furkiozknn\.github\.io/([a-z0-9-]+)/", text)))


def main():
    games = games_from_readme()
    expected = set(games) | set(FIXED)
    found = []

    repos = api(f"users/{OWNER}/repos?type=owner&per_page=100") or []
    public = {r["name"]: r for r in repos if not r.get("private")}
    for name in sorted(set(public) - expected):
        found.append(f"`{name}` is public but is not a game, the hub, the profile or social-videos")
    for name in sorted(expected - set(public)):
        found.append(f"`{name}` is listed but is not a public repository")

    st, _ = get(HUB)
    if st != 200:
        found.append(f"hub {HUB} answers {st}")

    for name in sorted(expected & set(public)):
        r = public[name]
        if name in games:
            home = f"{HUB}{name}/"
            if not r.get("description"):
                found.append(f"`{name}`: no description")
            if not r.get("topics"):
                found.append(f"`{name}`: no topics")
            if (r.get("homepage") or "").rstrip("/") + "/" != home:
                found.append(f"`{name}`: homepage is `{r.get('homepage')}`, expected `{home}`")
            st, _ = get(home)
            if st != 200:
                found.append(f"`{name}`: play page {home} answers {st}")
            st, _ = get(f"https://raw.githubusercontent.com/{OWNER}/{name}/main/docs/banner.svg")
            if st != 200:
                found.append(f"`{name}`: docs/banner.svg answers {st}")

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

    print(f"### Showcase check\n\n{len(games)} games from README.md, {len(expected)} repositories expected public.\n")
    if found:
        print(f"**{len(found)} finding(s):**\n")
        for f in found:
            print("- " + f)
        return 1
    print("No findings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
