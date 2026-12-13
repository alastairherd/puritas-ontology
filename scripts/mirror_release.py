"""Copy a checksum-pinned database release to the catalogue's GitLab project."""

import json
import os
import re
import shutil
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

from export_catalog import DATABASES, RELEASE

PROJECT = "https://gitlab.com/api/v4/projects/89861521"
UPSTREAM = "https://api.github.com/repositories/1483270319/releases/tags/"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public(url, method="GET"):
    try:
        with urlopen(Request(url, method=method), timeout=60) as response:
            if method == "HEAD":
                return response.headers.get("X-Checksum-Sha256", "")
            return json.load(response)
    except HTTPError as error:
        if error.code != 404:
            raise
        return None


def write(endpoint, data, size, method, content_type):
    headers = {
        "JOB-TOKEN": os.environ["CI_JOB_TOKEN"],
        "Content-Type": content_type,
        "Content-Length": str(size),
    }
    req = Request(PROJECT + endpoint, data=data, method=method, headers=headers)
    with build_opener(NoRedirect()).open(req, timeout=900) as response:
        if response.status != 201:
            raise RuntimeError(f"Unexpected upload status {response.status}")


def mirror():
    if os.environ.get("CI_PROJECT_URL") != "https://gitlab.com/alastair26/puritas-ontology":
        return
    version = re.search(r"/(v\d+\.\d+\.\d+)/(?:downloads/)?$", RELEASE).group(1)
    if public(f"{PROJECT}/releases/{version}") is not None:
        return
    source = public(UPSTREAM + version)
    urls = {a["name"]: a["browser_download_url"] for a in source["assets"]}
    expected = dict(DATABASES.values())
    manifest = "".join(f"{expected[name]}  {name}\n" for name in sorted(expected))
    expected["SHA256SUMS"] = sha256(manifest.encode()).hexdigest()
    links = []
    for name, digest in expected.items():
        endpoint = f"/packages/generic/puritas-databases/{version}/{name}"
        url = PROJECT + endpoint
        print(f"Checking {url}", flush=True)
        current = public(url, "HEAD")
        if current is None:
            with TemporaryDirectory() as work:
                path = Path(work) / name
                with urlopen(urls[name], timeout=180) as src, path.open("wb") as dest:
                    shutil.copyfileobj(src, dest, length=1024 * 1024)
                with path.open("rb") as data:
                    if file_digest(data, "sha256").hexdigest() != digest:
                        raise ValueError(f"Source digest mismatch for {name}")
                    data.seek(0)
                    write(endpoint, data, path.stat().st_size, "PUT", "application/octet-stream")
            current = public(url, "HEAD")
        if current != digest:
            raise ValueError(f"Mirror digest mismatch for {name}")
        links.append({"name": name, "url": url, "direct_asset_path": "/" + name, "link_type": "package"})
    release = {
        "name": source["name"],
        "tag_name": version,
        "ref": os.environ["CI_COMMIT_SHA"],
        "description": source["body"],
        "assets": {"links": links},
    }
    body = json.dumps(release).encode()
    write("/releases", body, len(body), "POST", "application/json")


if __name__ == "__main__":
    mirror()
