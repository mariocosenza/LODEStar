import math
import unicodedata
import polars as pl
from InquirerPy import inquirer
from InquirerPy.base.control import Choice
from InquirerPy.separator import Separator
from InquirerPy.utils import get_style


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad_display(text: str, width: int, align: str = "<") -> str:
    clean = text.replace("\n", " ").strip()
    if _display_width(clean) > width:
        out, cur_w = "", 0
        for ch in clean:
            ch_w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
            if cur_w + ch_w > width - 3:
                break
            out += ch
            cur_w += ch_w
        clean = out + "..."
    pad = max(0, width - _display_width(clean))
    return (" " * pad + clean) if align == ">" else (clean + " " * pad)


class DatasetSelectorUI:
    STYLE = get_style({
        "questionmark": "#e5c07b bold", "question": "#abb2bf bold",
        "pointer": "#61afef bold", "checkbox": "#98c379 bold",
        "selected": "#98c379", "separator": "#5c6370", "instruction": "#7f848e",
    }, style_override=False)

    _NEXT, _PREV, _SEARCH, _CLEAR = "__NEXT__", "__PREV__", "__SEARCH__", "__CLEAR__"

    def __init__(self, page_size: int = 15, max_lod_size_mb: float = 500.0) -> None:
        self.page_size = page_size
        self.max_lod_size_mb = max_lod_size_mb

    def select(self, datasets_df: pl.DataFrame) -> pl.DataFrame:
        if datasets_df.is_empty():
            return datasets_df
        indexed_df = datasets_df.with_row_index("_row_idx")
        selected_ids: set[int] = set()
        for row in indexed_df.iter_rows(named=True):
            is_lod = "lod" in str(row.get("source") or "").lower()
            raw_size = row.get("size_mb")
            size_val = float(raw_size) if isinstance(raw_size, (int, float)) else None
            lod_over = bool(is_lod and size_val is not None and size_val > self.max_lod_size_mb)
            if bool(row.get("is_downloaded")) or (bool(row.get("preselected")) and not lod_over):
                selected_ids.add(int(row["_row_idx"]))

        query, page = "", 0
        while True:
            if query:
                q = query.lower()
                filtered_df = indexed_df.filter(
                    pl.col("record_title").fill_null("").str.to_lowercase().str.contains(q, literal=True)
                    | pl.col("source").fill_null("").str.to_lowercase().str.contains(q, literal=True)
                    | pl.col("domain").fill_null("").str.to_lowercase().str.contains(q, literal=True)
                    | pl.col("rdf_format").fill_null("").str.to_lowercase().str.contains(q, literal=True)
                )
            else:
                filtered_df = indexed_df

            total_rows = filtered_df.height
            total_pages = max(1, math.ceil(total_rows / self.page_size))
            page = max(0, min(page, total_pages - 1))
            page_df = filtered_df.slice(page * self.page_size, self.page_size)

            choices = self._build_choices(page_df, selected_ids, page, total_pages, query)
            f_note = f" | Filter: '{query}'" if query else ""
            prompt = inquirer.checkbox(
                message=(
                    f"Select KGs [Page {page + 1}/{total_pages} | {total_rows} rows | "
                    f"{len(selected_ids)} selected{f_note}] (LOD <= {self.max_lod_size_mb:.0f} MB)"
                ),
                choices=choices, style=self.STYLE, cycle=False,
                instruction="(Space: toggle | n/right: next | p/left: prev | /: search | Enter: confirm)",
                transformer=lambda res: f"{len([x for x in res if isinstance(x, int)])} dataset(s) confirmed",
            )

            action_box: dict[str, str | None] = {"next_act": None}

            def _exit_act(event, target_act: str | None) -> None:
                action_box["next_act"] = target_act
                vals = [c["value"] for c in prompt.content_control.choices if c.get("enabled") and isinstance(c.get("value"), int)]
                event.app.exit(result=vals)

            @prompt.register_kb("n")
            @prompt.register_kb("right")
            def _k_next(e) -> None:
                if page < total_pages - 1:
                    _exit_act(e, self._NEXT)

            @prompt.register_kb("p")
            @prompt.register_kb("left")
            def _k_prev(e) -> None:
                if page > 0:
                    _exit_act(e, self._PREV)

            @prompt.register_kb("/")
            def _k_srch(e) -> None:
                _exit_act(e, self._SEARCH)

            @prompt.register_kb("enter")
            def _k_ent(e) -> None:
                fv = prompt.content_control.selection.get("value")
                _exit_act(e, fv if fv in (self._NEXT, self._PREV, self._SEARCH, self._CLEAR) else None)

            result = prompt.execute()
            page_ids = set(page_df["_row_idx"].to_list())
            selected_ids = (selected_ids - page_ids) | {x for x in result if isinstance(x, int)}

            chosen_act = action_box["next_act"] or next((a for a in (self._NEXT, self._PREV, self._SEARCH, self._CLEAR) if a in result), None)
            if chosen_act == self._NEXT:
                page = min(total_pages - 1, page + 1)
            elif chosen_act == self._PREV:
                page = max(0, page - 1)
            elif chosen_act == self._SEARCH:
                query = inquirer.text(message="Search (blank to reset):", default=query, style=self.STYLE).execute().strip()
                page = 0
            elif chosen_act == self._CLEAR:
                query, page = "", 0
            else:
                break

        return datasets_df.clear() if not selected_ids else indexed_df.filter(pl.col("_row_idx").is_in(list(selected_ids))).drop("_row_idx")

    def _build_choices(self, page_df: pl.DataFrame, selected_ids: set[int], page: int, total_pages: int, query: str) -> list:
        choices: list = [Choice(self._NEXT, name=f">> Next Page ({page + 2}/{total_pages}) [n / right]", enabled=False)] if page < total_pages - 1 else []
        if page > 0:
            choices.append(Choice(self._PREV, name=f"<< Previous Page ({page}/{total_pages}) [p / left]", enabled=False))
        choices.append(Choice(self._SEARCH, name=">> Search / Filter datasets... [/]", enabled=False))
        if query:
            choices.append(Choice(self._CLEAR, name=f"xx Clear search filter ('{query}')", enabled=False))
        choices.append(Separator(f"  {'SOURCE':<11} {'ACCESS':<13} {'TITLE':<40} {'DOMAIN':<16} {'SIZE':>9}  STATUS"))
        if page_df.is_empty():
            choices.append(Separator("  No datasets match your search filter."))
        else:
            for r in page_df.iter_rows(named=True):
                choices.append(Choice(r["_row_idx"], name=self._format_row(r), enabled=r["_row_idx"] in selected_ids))
        choices.append(Separator("  " + "-" * 108))
        return choices

    def _format_row(self, row: dict) -> str:
        src = str(row.get("source") or "UNKNOWN").strip().upper()
        has_dl, has_sp = bool(row.get("downloads")), bool(row.get("sparql_url"))
        acc = str(row.get("access_type") or "").lower()
        acc_txt = "[FULL+SPARQL]" if ((has_dl and has_sp) or "both" in acc) else ("[SPARQL ONLY]" if (has_sp or "sparql" in acc) else "[FULL DUMP]")
        title = str(row.get("record_title") or row.get("filename") or row.get("repo_or_id") or "Untitled")
        raw_size = row.get("size_mb")
        size_val = float(raw_size) if isinstance(raw_size, (int, float)) else None
        size_txt = f"{size_val:.1f} MB" if size_val is not None else "N/A"
        badges = (["[DOWNLOADED]"] if bool(row.get("is_downloaded")) else []) + (
            [f"[LOD > {self.max_lod_size_mb:.0f}MB SKIP]"] if ("LOD" in src and size_val is not None and size_val > self.max_lod_size_mb)
            else ([f"[LOD <= {self.max_lod_size_mb:.0f}MB]"] if "LOD" in src else [])
        )
        return f"{_pad_display(f'[{src}]', 11)} {_pad_display(acc_txt, 13)} {_pad_display(title, 40)} {_pad_display(str(row.get('domain') or 'general'), 16)} {_pad_display(size_txt, 9, '>')}  {' '.join(badges)}".rstrip()
