"""Generate Neofetch-style dark_mode.svg and light_mode.svg for GitHub Profile."""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

import requests

# ---------------------------------------------------------------------------
# User Profile Configuration (Edit these fields to customize your profile)
# ---------------------------------------------------------------------------
USER_NAME = os.getenv("GITHUB_USERNAME", "quocvuong2210")
PROFILE = {
    "handle": f"{USER_NAME}@github",
    "name": "Bùi Quốc Vương",
    "os": "Windows 10, Linux",
    "languages_programming": "Java, Python, TypeScript, JavaScript, SQL",
    "languages_computer": "HTML, CSS, JSON, YAML, XML",
    "languages_real": "Vietnamese, English",
    "email": "buiquocvuong2310@gmail.com",
    "phone": "0702399908",
    "github": USER_NAME,
}

GRAPHQL_URL = "https://api.github.com/graphql"
RIGHT_COL_WIDTH = 68  # Character width for right-hand neofetch block

THEMES = {
    "dark": {
        "bg": "#161b22",
        "border": "#30363d",
        "ascii": "#c9d1d9",
        "header": "#58a6ff",
        "key": "#ffa657",
        "value": "#a5d6ff",
        "dots": "#484f58",
        "add": "#3fb950",
        "del": "#f85149",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "ascii": "#24292f",
        "header": "#0969da",
        "key": "#bc4c00",
        "value": "#0550ae",
        "dots": "#8c959f",
        "add": "#1a7f37",
        "del": "#cf222e",
    },
}


def graphql_query(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    """Execute a GitHub GraphQL API request."""
    headers = {"Authorization": f"bearer {token}"}
    resp = requests.post(
        GRAPHQL_URL,
        json={"query": query, "variables": variables},
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if "errors" in payload:
        raise RuntimeError(f"GitHub GraphQL error: {payload['errors']}")
    return payload["data"]


def fetch_loc_for_repo(owner: str, name: str, token: str) -> tuple[int, int]:
    """Sum added and deleted lines across commits on the default branch of a repo."""
    query = """
    query($owner: String!, $name: String!, $cursor: String) {
      repository(owner: $owner, name: $name) {
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 100, after: $cursor) {
                pageInfo { hasNextPage endCursor }
                edges {
                  node {
                    additions
                    deletions
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    added = 0
    deleted = 0
    cursor = None
    for _ in range(10):  # Cap pagination to 1000 commits per repo to avoid timeouts
        data = graphql_query(query, {"owner": owner, "name": name, "cursor": cursor}, token)
        branch = (data.get("repository") or {}).get("defaultBranchRef")
        if not branch or not branch.get("target"):
            break
        history = branch["target"]["history"]
        for edge in history.get("edges", []):
            node = edge.get("node") or {}
            added += node.get("additions", 0)
            deleted += node.get("deletions", 0)
        page_info = history.get("pageInfo") or {}
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")
    return added, deleted


def fetch_github_stats(username: str, token: str) -> dict[str, int]:
    """Fetch user statistics from GitHub GraphQL API."""
    query = """
    query($login: String!) {
      user(login: $login) {
        followers { totalCount }
        repositoriesContributedTo(
          first: 1
          contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
        ) { totalCount }
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
        }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
          totalCount
          nodes {
            name
            stargazerCount
          }
        }
      }
    }
    """
    data = graphql_query(query, {"login": username}, token)
    user = data["user"]
    repos = user["repositories"]
    stars = sum(repo["stargazerCount"] for repo in repos["nodes"])
    contribs = user["contributionsCollection"]
    commits = contribs["totalCommitContributions"] + contribs["restrictedContributionsCount"]

    loc_added = 0
    loc_deleted = 0
    for repo in repos["nodes"]:
        try:
            a, d = fetch_loc_for_repo(username, repo["name"], token)
            loc_added += a
            loc_deleted += d
        except Exception as exc:  # Skip individual repo failures gracefully
            print(f"Warning: could not fetch LOC for {repo['name']}: {exc}")

    return {
        "repos": repos["totalCount"],
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "stars": stars,
        "commits": commits,
        "followers": user["followers"]["totalCount"],
        "loc_total": loc_added - loc_deleted,
        "loc_added": loc_added,
        "loc_deleted": loc_deleted,
    }


def load_ascii_art(path: Path) -> list[str]:
    """Load ASCII art lines from file."""
    return path.read_text(encoding="utf-8").splitlines()


def make_kv_tspans(key: str, value: str, theme: dict[str, str], width: int = RIGHT_COL_WIDTH) -> str:
    """Format a `. Key: ...... Value` line with aligned dot-leader padding."""
    prefix = f". {key}: "
    dots_count = max(2, width - len(prefix) - len(value))
    dots = "." * dots_count
    return (
        f'<tspan fill="{theme["key"]}">{html.escape(prefix)}</tspan>'
        f'<tspan fill="{theme["dots"]}">{dots} </tspan>'
        f'<tspan fill="{theme["value"]}">{html.escape(value)}</tspan>'
    )


def make_section_header(title: str, theme: dict[str, str], width: int = RIGHT_COL_WIDTH, prefix: str = "- ") -> str:
    """Format a `- Section -------` header line."""
    label = f"{prefix}{title} " if title else ""
    dashes = "-" * max(2, width - len(label))
    return (
        f'<tspan fill="{theme["header"]}" font-weight="bold">{html.escape(label)}</tspan>'
        f'<tspan fill="{theme["dots"]}">{dashes}</tspan>'
    )


def make_dual_stat_tspans(
    k1: str, v1: str, k2: str, v2: str, theme: dict[str, str], width: int = RIGHT_COL_WIDTH
) -> str:
    """Format a two-column stat line like `. Repos: ... 10 | Stars: ... 5`."""
    half = (width - 3) // 2
    left = make_kv_tspans(k1, v1, theme, width=half)
    right_prefix = f"{k2}: "
    dots_count = max(2, (width - half - 3) - len(right_prefix) - len(v2))
    right = (
        f'<tspan fill="{theme["key"]}">{html.escape(right_prefix)}</tspan>'
        f'<tspan fill="{theme["dots"]}">{"." * dots_count} </tspan>'
        f'<tspan fill="{theme["value"]}">{html.escape(v2)}</tspan>'
    )
    sep = f'<tspan fill="{theme["dots"]}"> | </tspan>'
    return f"{left}{sep}{right}"


def make_loc_tspans(stats: dict[str, int], theme: dict[str, str], width: int = RIGHT_COL_WIDTH) -> str:
    """Format the Lines of Code stat line with green ++ and red -- highlights."""
    key = ". Lines of Code on GitHub: "
    total_str = f"{stats['loc_total']:,}"
    add_str = f"{stats['loc_added']:,}++"
    del_str = f"{stats['loc_deleted']:,}--"
    val_plain = f"{total_str} ( {add_str}, {del_str} )"
    dots_count = max(2, width - len(key) - len(val_plain))
    return (
        f'<tspan fill="{theme["key"]}">{html.escape(key)}</tspan>'
        f'<tspan fill="{theme["dots"]}">{"." * dots_count} </tspan>'
        f'<tspan fill="{theme["value"]}">{total_str}</tspan>'
        f'<tspan fill="{theme["dots"]}"> ( </tspan>'
        f'<tspan fill="{theme["add"]}">{add_str}</tspan>'
        f'<tspan fill="{theme["dots"]}">, </tspan>'
        f'<tspan fill="{theme["del"]}">{del_str}</tspan>'
        f'<tspan fill="{theme["dots"]}"> )</tspan>'
    )


def render_svg(ascii_lines: list[str], stats: dict[str, int], theme_name: str) -> str:
    """Render the complete Neofetch SVG for the given theme."""
    t = THEMES[theme_name]
    ascii_line_height = 14
    info_line_height = 17
    ascii_y_start = 36
    info_y_start = 40

    ascii_elements = []
    for idx, line in enumerate(ascii_lines):
        y = ascii_y_start + idx * ascii_line_height
        ascii_elements.append(
            f'    <text x="20" y="{y}" fill="{t["ascii"]}" xml:space="preserve">{html.escape(line)}</text>'
        )

    info_rows: list[str | None] = [
        make_section_header(PROFILE["handle"], t, prefix=""),
        make_kv_tspans("Name", PROFILE["name"], t),
        make_kv_tspans("OS", PROFILE["os"], t),
        None,
        make_kv_tspans("Languages.Programming", PROFILE["languages_programming"], t),
        make_kv_tspans("Languages.Computer", PROFILE["languages_computer"], t),
        make_kv_tspans("Languages.Real", PROFILE["languages_real"], t),
        None,
        make_section_header("Contact", t),
        make_kv_tspans("Email", PROFILE["email"], t),
        make_kv_tspans("Phone", PROFILE["phone"], t),
        make_kv_tspans("GitHub", PROFILE["github"], t),
        None,
        make_section_header("GitHub Stats", t),
        make_dual_stat_tspans(
            "Repos",
            f"{stats['repos']} (Contributed: {stats['contributed']})",
            "Stars",
            f"{stats['stars']:,}",
            t,
        ),
        make_dual_stat_tspans(
            "Commits",
            f"{stats['commits']:,}",
            "Followers",
            f"{stats['followers']:,}",
            t,
        ),
        make_loc_tspans(stats, t),
    ]

    info_elements = []
    for idx, row in enumerate(info_rows):
        if row is None:
            continue
        y = info_y_start + idx * info_line_height
        info_elements.append(
            f'    <text x="475" y="{y}" xml:space="preserve">{row}</text>'
        )

    svg_height = max(ascii_y_start + len(ascii_lines) * ascii_line_height + 20, 460)
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="{svg_height}" viewBox="0 0 1050 {svg_height}">',
            "  <style>",
            "    text {",
            '      font-family: "Consolas", "SFMono-Regular", "Liberation Mono", "Menlo", monospace;',
            "      font-size: 13px;",
            "    }",
            "    #ascii-art text {",
            "      font-size: 11px;",
            "    }",
            "  </style>",
            f'  <rect x="1" y="1" width="1048" height="{svg_height - 2}" rx="10" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1.5"/>',
            '  <g id="ascii-art">',
            *ascii_elements,
            "  </g>",
            '  <g id="neofetch-info">',
            *info_elements,
            "  </g>",
            "</svg>",
            "",
        ]
    )


def main() -> None:
    root = Path(__file__).resolve().parent
    ascii_lines = load_ascii_art(root / "ascii_art.txt")

    token = os.getenv("ACCESS_TOKEN", "").strip()
    if token:
        stats = fetch_github_stats(USER_NAME, token)
    else:
        print("ACCESS_TOKEN not set — rendering preview SVGs with placeholder stats.")
        stats = {
            "repos": 0,
            "contributed": 0,
            "stars": 0,
            "commits": 0,
            "followers": 0,
            "loc_total": 0,
            "loc_added": 0,
            "loc_deleted": 0,
        }

    for theme_name in ("dark", "light"):
        svg_content = render_svg(ascii_lines, stats, theme_name)
        out_path = root / f"{theme_name}_mode.svg"
        out_path.write_text(svg_content, encoding="utf-8")
        print(f"Generated {out_path.name}")


if __name__ == "__main__":
    main()
