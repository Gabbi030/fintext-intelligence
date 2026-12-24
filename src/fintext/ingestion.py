"""Offline boundary for already downloaded Eastmoney Scrapy items."""
from collections.abc import Iterable, Mapping
from typing import Protocol


class ItemSource(Protocol):
    def items(self) -> Iterable[Mapping]: ...


def split_items(items):
    """Allowlist the fields needed by processing. Never pass through account metadata."""
    rows = []
    for item in items:
        comment = item.get("reply_id") is not None
        kind = "comment" if comment else "post"
        if item.get("kind", kind) != kind:
            raise ValueError("Item and stream disagree")
        keys = ("reply_id", "source_post_id") if comment else ("post_id",)
        if any(type(item.get(k)) is not int or item[k] <= 0 for k in keys):
            raise ValueError("Missing or invalid Eastmoney key")
        if comment:
            row = dict(reply_id=item["reply_id"], source_post_id=item["source_post_id"],
                       reply_text=item.get("reply_text"),
                       reply_publish_time=item.get("reply_publish_time") or item.get("reply_time"),
                       source_post_code=item.get("source_post_code"))
        else:
            row = dict(post_id=item["post_id"], post_content=item.get("post_content"),
                       post_publish_time=item.get("post_publish_time"),
                       post_last_time=item.get("post_last_time"), stockbar_code=item.get("stockbar_code"))
        rows.append(dict(row, kind=kind))
    return rows


class EastmoneyExport:
    def __init__(self, batch):
        self.batch = batch

    def items(self):
        return self.batch.pair(0, "{k}s_raw.jsonl")


def ingest(source: ItemSource):
    return split_items(source.items())
