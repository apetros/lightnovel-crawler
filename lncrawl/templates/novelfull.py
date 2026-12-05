import re
from typing import Iterable, Optional
from urllib.parse import urlencode

from ..core import BrowserTemplate, Chapter, Novel, PageSoup, Volume
from ..exceptions import LNException


class NovelFullTemplate(BrowserTemplate):
    is_template = True

    search_item_list_selector = "#list-page .row h3[class*='title'] > a"
    search_item_title_selector = "h3.title"
    search_item_info_selector = "span.chapter"

    # The second selector of each pair matches the redesigned layout used by
    # novgo.net and novelfull.net (id on #list-chapter / #novel-score).
    novel_title_selector = "h3.title, .m-desc h1.tit"
    novel_cover_selector = ".book img, .m-imgtxt img"
    novel_author_selector = (
        ".info a[href*='/a/'], .info a[href*='/au/'], .info a[href*='author'], "
        ".m-imgtxt a[href*='author']"
    )
    novel_tags_selector = ".info a[href*='/au/']"
    novel_synopsis_selector = ".desc-text, #novel-summary-inner"
    novel_id_selector = (
        "#rating[data-novel-id], #list-chapter[data-novel-id], #novel-score[data-novel-id]"
    )

    chapter_list_selector = "ul.list-chapter > li > a[href], select > option[value]"
    chapter_body_selector = "#chr-content, #chapter-content"

    def build_search_url(self, query: str) -> str:
        return f"{self.scraper.origin}search?{urlencode({'keyword': query})}"

    def parse_search_item_title(self, soup: PageSoup) -> str:
        return soup.get_attr("title") or soup.text

    def parse_tags(self, soup: PageSoup, novel: Novel) -> None:
        novel.tags = []
        info_section = soup.select_one(".info, .info-meta")
        if not info_section:
            return
        for li in info_section.select("li"):
            header = li.select_one("h3")
            if not header or ("Genre" not in header.text and "Tag" not in header.text):
                continue
            for a in li.select("a"):
                if a and a.text.strip():
                    novel.tags.append(a.text.strip())

    def select_chapter_tags(
        self,
        tag: PageSoup,
        novel: Novel,
        volume: Optional[Volume] = None,
    ) -> Iterable[PageSoup]:
        id_tag = tag.select_one(self.novel_id_selector)
        nl_id = id_tag["data-novel-id"] if id_tag else None
        if not nl_id:
            raise LNException("No novel_id found")
        expected = self._listed_chapter_count(tag)

        script = tag.find("script", string=re.compile(r"ajaxChapterOptionUrl\s+="))
        if script:
            url = f"{self.scraper.origin}ajax-chapter-option?novelId={nl_id}"
        else:
            url = f"{self.scraper.origin}ajax/chapter-archive?novelId={nl_id}"

        soup = self.scraper.get_soup(url)
        items = [
            item
            for item in soup.select("ul.list-chapter > li > a[href], select > option[value]")
            if self._is_chapter_target(item["href"] or item["value"])
        ]
        # A short list would make lncrawl drop the chapters beyond it, so
        # refuse one that is shorter than the total the novel page states.
        if expected and len(items) < expected:
            raise LNException(
                f"Chapter list has {len(items)} entries, page states {expected}"
            )
        return items

    @staticmethod
    def _is_chapter_target(target: Optional[str]) -> bool:
        target = (target or "").strip()
        return bool(target) and not target.startswith("#") and "#" not in target

    @staticmethod
    def _listed_chapter_count(tag: PageSoup) -> int:
        total = tag.select_one("#list-chapter[data-total-chapters]")
        try:
            return int(total["data-total-chapters"]) if total else 0
        except (TypeError, ValueError):
            return 0

    def parse_chapter_url(self, soup: PageSoup, chapter: Chapter) -> None:
        chapter.url = self.absolute_url(soup["href"] or soup["value"])

    def parse_chapter_body(self, soup: PageSoup, chapter: Chapter) -> None:
        soup.decompose("div")
        chapter.body = self.cleaner.extract_contents(soup)
