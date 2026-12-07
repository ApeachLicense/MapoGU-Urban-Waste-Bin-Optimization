from zipfile import ZipFile

import pytest

from src.prepare_population import aggregate_population


def test_population_reads_extra_fields_without_shifting_columns(tmp_path):
    folder = tmp_path / "population_short_term_foreign"
    folder.mkdir()
    path = folder / "250_FORN_TEMP_202609.zip"
    header = "일자,시간,행정동코드,250M격자,생활인구합계"
    with ZipFile(path, "w") as archive:
        for day in ("20260901", "20260902"):
            rows = [
                f"{day},{hour:02d},11440540     ,다사00000000,"
                f"{'*' if hour == 0 and day.endswith('01') else '4.5'},extra,extra"
                for hour in range(24)
            ]
            archive.writestr(f"250_FORN_TEMP_{day}.csv", ("\n".join([header, *rows])).encode("cp949"))
    hourly, summary = aggregate_population(
        tmp_path, "short_term_foreign", "2026-09-01", "2026-09-02", "11440"
    )
    midnight = hourly.loc[hourly["hour"].eq(0)].iloc[0]
    assert midnight["grid_id"] == "다사00000000"
    assert midnight["mean_published_total"] == pytest.approx(2.25)
    assert midnight["reported_days"] == 2
    assert summary["masked_rows"] == 1
