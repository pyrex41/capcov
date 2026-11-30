"""capcov-system-adapter-v2 for a RealWorld backend: `adapter.py BASE_URL`.

Each case gets fresh users and articles (the API has no reset), so real names
carry a random suffix that is removed again when observing.

What is observed and what is inferred:
  * replies and rejections come from the command's HTTP response;
  * counts, titles and authors come from an anonymous GET afterwards;
  * who favorited what comes from a GET as each user;
  * favorite row keys, row order and effect order are NOT visible in the API.
    They are filled in from the starting state and the "mark" argument.
"""

import json
import secrets
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
REJECTIONS = {401: "unauthenticated", 404: "not-found"}


def call(method, path, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Token " + token
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return error.code, None


def expect(status, wanted, what):
    if status not in wanted:
        raise SystemExit(f"{what}: unexpected HTTP {status}")


def main():
    request = json.load(sys.stdin)["request"]
    if request.get("fault", "none") != "none":
        raise SystemExit("this adapter injects no faults")
    state, args, command = request["state"], request["args"], request["command"]
    nonce = secrets.token_hex(5)
    rows = lambda table: [r for r in state if r["table"] == table]

    tokens, names = {}, {}
    for row in rows("user"):
        real = row["key"] + nonce
        names[real] = row["key"]
        status, body = call("POST", "/api/users", body={"user": {
            "username": real, "email": real + "@example.com", "password": secrets.token_hex(12)}})
        expect(status, (200, 201), "register")
        tokens[row["key"]] = body["user"]["token"]

    slugs = {}
    for row in rows("article"):
        status, body = call("POST", "/api/articles", tokens[row["fields"]["author"]], {"article": {
            "title": row["fields"]["title"] + " " + nonce, "description": "d", "body": "b"}})
        expect(status, (200, 201), "create article")
        slugs[row["key"]] = body["article"]["slug"]
    for row in rows("favorite"):
        status, _ = call("POST", f"/api/articles/{slugs[row['fields']['article']]}/favorite",
                         tokens[row["fields"]["user"]])
        expect(status, (200,), "set up favorite")

    def view(article):
        """Model-level (title, author, favorites) of one API article."""
        title = article["title"]
        if title.endswith(" " + nonce):
            title = title[: -len(nonce) - 1]
        author = article["author"]["username"]
        return title, names.get(author, author), str(article["favoritesCount"])

    viewer = args["viewer"]
    path = "/api/articles/" + slugs.get(args["slug"], args["slug"] + "-" + nonce)
    method = {"favorite": "POST", "unfavorite": "DELETE", "read": "GET"}[command]
    if command != "read":
        path_command = path + "/favorite"
    else:
        path_command = path
    status, body = call(method, path_command, tokens.get(viewer))
    reply = None
    if status == 200:
        outcome = ["ok"]
        article = body["article"]
        title, author, count = view(article)
        mine = [[viewer, [["user", viewer]]]] if article["favorited"] else []
        reply = [["reply-value", "title", title], ["reply-value", "author", author],
                 ["reply-value", "favorites", count], ["reply-rows", "favorited", mine]]
    elif status in REJECTIONS:
        outcome = ["fail", ["rejected", REJECTIONS[status]]]
    else:
        raise SystemExit(f"{command}: unexpected HTTP {status}")

    observed = {}
    for key, slug in slugs.items():
        status, body = call("GET", "/api/articles/" + slug)
        expect(status, (200,), "observe article")
        title, author, count = view(body["article"])
        observed[key] = {"title": title, "author": author, "favorites": count}
    pairs = set()
    for user, token in tokens.items():
        for key, slug in slugs.items():
            status, body = call("GET", "/api/articles/" + slug, token)
            expect(status, (200,), "observe favorite")
            if body["article"]["favorited"]:
                pairs.add((user, key))

    after, effects, kept = [], [], set()
    for row in state:
        if row["table"] == "favorite":
            pair = (row["fields"]["user"], row["fields"]["article"])
            if pair not in pairs:
                effects.append(["delete", "favorite", row["key"]])
                continue
            kept.add(pair)
        after.append(row)
    for user, key in sorted(pairs - kept):
        expected_pair = (viewer, args["slug"]) == (user, key) and "mark" in args
        mark = args["mark"] if expected_pair else f"unplanned:{user}:{key}"
        fields = {"user": user, "article": key}
        after.append({"table": "favorite", "key": mark, "fields": fields})
        effects.append(["create", "favorite", mark, [["article", key], ["user", user]]])
    for index, row in enumerate(after):
        if row["table"] == "article":
            fields = observed[row["key"]]
            for name in ("author", "favorites", "title"):
                if fields[name] != row["fields"][name]:
                    effects.append(["put", "article", row["key"], name, fields[name]])
            after[index] = {"table": "article", "key": row["key"], "fields": fields}

    result = {"outcome": outcome, "state": after, "effects": effects}
    if reply is not None:
        result["reply"] = reply
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()
