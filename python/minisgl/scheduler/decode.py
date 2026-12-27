from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Set

from minisgl.core import Batch, Req
from minisgl.utils import div_ceil


@dataclass
class DecodeManager:
    page_size: int
    running_reqs: Set[Req] = field(default_factory=set)

    def filter_reqs(self, reqs: Iterable[Req]) -> None:
        self.running_reqs = {req for req in self.running_reqs.union(reqs) if req.can_decode}

    def remove_req(self, req: Req) -> None:
        self.running_reqs.discard(req)

    def abort_req(self, uid: int) -> Req | None:
        for req in self.running_reqs:
            if req.uid == uid:
                self.running_reqs.remove(req)
                return req
        return None

    @property
    def inflight_tokens(self) -> int: ## exact page-aligned future KV tokens required for decode
        # [original]
        # tokens_reserved = (self.page_size - 1) * len(self.running_reqs)  # 1 page reserved
        # return sum(req.remain_len for req in self.running_reqs) + tokens_reserved
        page_size = self.page_size
        needed_pages = 0
        for req in self.running_reqs:
            allocated_pages = div_ceil(req.cached_len, page_size)
            max_kv_len = max(req.cached_len, req.max_device_len - 1)
            total_pages = div_ceil(max_kv_len, page_size)
            needed_pages += total_pages - allocated_pages
        return needed_pages * page_size

    def schedule_next_batch(self) -> Batch | None:
        if not self.runnable:
            return None
        return Batch(reqs=sorted(self.running_reqs, key=lambda req: req.uid), phase="decode")

    @property
    def runnable(self) -> bool:
        return len(self.running_reqs) > 0
