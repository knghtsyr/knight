"""Reads robots.txt and answers one question: may we fetch this path?

Follows RFC 9309: use the group that names our bot, otherwise the "*" group;
inside it the longest matching rule wins, and Allow wins a tie.
"""
import re
from urllib.parse import unquote


class Robots:
    def __init__(self, rules=(), crawl_delay=0.0):
        self.rules = list(rules)  # (is_allow, pattern)
        self.crawl_delay = crawl_delay
        self.sitemaps = []  # addresses of the site's own lists of its pages

    @classmethod
    def allow_all(cls):
        return cls()

    @classmethod
    def deny_all(cls):
        return cls([(False, "/")])

    @classmethod
    def parse(cls, text, bot_name):
        sitemaps = []
        groups = {}  # agent name -> {"rules": [...], "delay": float}
        agents, in_rules = [], False
        for line in text.splitlines():
            key, colon, value = line.split("#", 1)[0].partition(":")
            if not colon:
                continue
            key, value = key.strip().lower(), value.strip()
            if key == "sitemap":  # belongs to no group
                sitemaps.append(value)
            elif key == "user-agent":
                if in_rules:  # a rule came before this line, so a new group starts
                    agents, in_rules = [], False
                agent = value.split("/")[0].strip().lower()
                agents.append(agent)
                groups.setdefault(agent, {"rules": [], "delay": 0.0})
            elif key in ("allow", "disallow", "crawl-delay"):
                in_rules = True
                for agent in agents:
                    if key == "crawl-delay":
                        try:
                            groups[agent]["delay"] = float(value)
                        except ValueError:
                            pass
                    elif value:  # an empty Disallow forbids nothing
                        groups[agent]["rules"].append((key == "allow", value))
        group = groups.get(bot_name.lower()) or groups.get("*")
        robots = cls(group["rules"], group["delay"]) if group else cls()
        robots.sitemaps = sitemaps
        return robots

    def allowed(self, path):
        path = unquote(path)
        best_length, best_answer = -1, True
        for is_allow, pattern in self.rules:
            if not _matches(unquote(pattern), path):
                continue
            longer = len(pattern) > best_length
            tie_for_allow = len(pattern) == best_length and is_allow
            if longer or tie_for_allow:
                best_length, best_answer = len(pattern), is_allow
        return best_answer


def _matches(pattern, path):
    """Rules are prefixes; "*" means anything and a final "$" means end of URL."""
    anchored = pattern.endswith("$")
    if anchored:
        pattern = pattern[:-1]
    regex = ".*".join(re.escape(part) for part in pattern.split("*"))
    return re.match(regex + ("$" if anchored else ""), path, re.S) is not None
