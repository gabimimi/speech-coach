from coach import metrics


SAMPLE = (
    "Um, so I think cities should definitely ban cars downtown. Like, the main reason is safety. "
    "You know, pedestrians get hit all the time. Uh, and the second reason is air quality. "
    "In Madrid, when they closed the center to cars, pollution dropped by a lot. "
    "So basically, I mean, it's better for everyone. That's my position."
)

UTTS = [
    {"id": "1", "text": "Um, so I think cities should definitely ban cars downtown.", "start_s": 0.0, "end_s": 3.5},
    {"id": "2", "text": "Like, the main reason is safety.", "start_s": 4.0, "end_s": 6.0},
    {"id": "3", "text": "You know, pedestrians get hit all the time.", "start_s": 9.5, "end_s": 12.0},  # 3.5 s gap
    {"id": "4", "text": "Uh, and the second reason is air quality.", "start_s": 12.5, "end_s": 15.0},
]


def test_tokenize_handles_contractions():
    assert metrics.tokenize("That's it, isn't it?") == ["that's", "it", "isn't", "it"]


def test_filler_counts_multiword_before_single():
    c = metrics.count_fillers("you know, I know that, like, um, I mean it.")
    assert c["you know"] == 1
    assert c["i mean"] == 1
    assert c["like"] == 1
    assert c["um"] == 1
    assert "know" not in c


def test_filler_breakdown_on_sample():
    c = metrics.count_fillers(SAMPLE)
    assert c["um"] == 1 and c["uh"] == 1
    assert c["like"] == 1 and c["you know"] == 1 and c["i mean"] == 1 and c["basically"] == 1


def test_mtld_is_higher_for_diverse_text():
    repetitive = metrics.tokenize("the cat sat on the mat " * 20)
    diverse = metrics.tokenize(
        "quantum gardens whisper beneath violet skies while curious otters assemble intricate "
        "machines from driftwood, copper, and forgotten melodies of distant lighthouses " * 3
    )
    assert metrics.mtld(diverse) > metrics.mtld(repetitive)


def test_band_score_shape():
    assert metrics.band_score(140, 70, 120, 165, 230) == 100
    assert metrics.band_score(95, 70, 120, 165, 230) == 50
    assert metrics.band_score(230, 70, 120, 165, 230) == 0
    assert metrics.falling_score(1.0, 2.0, 10.0) == 100
    assert metrics.falling_score(6.0, 2.0, 10.0) == 50


def test_compute_metrics_sample():
    m = metrics.compute_metrics(SAMPLE, UTTS, speaking_duration_s=30.0)
    assert m["words"] == len(metrics.tokenize(SAMPLE))
    assert abs(m["wpm"] - m["words"] * 2) < 0.1  # 30 s -> x2
    assert m["fillers"]["total"] == 6
    assert m["fillers"]["hard"] == 2
    assert m["pauses"]["long_pause_count"] == 1
    assert m["pauses"]["longest_pause_s"] == 3.5
    assert m["sentences"]["count"] == 7
    assert 0 <= m["deterministic_score"] <= 100
    assert set(m["sub_scores"]) == {"pace", "fillers", "vocabulary", "sentence_variety", "fluency", "time_use"}


def test_empty_transcript_does_not_crash():
    m = metrics.compute_metrics("", [], speaking_duration_s=0.0)
    assert m["words"] == 0 and m["wpm"] == 0
    assert m["fillers"]["total"] == 0


def test_fillers_from_versions_recovers_dropped_fillers():
    versions = {
        "1": ["um so I", "um so I think", "So I think cats are great."],   # final dropped the um
        "2": ["uh and uh", "and also they are quiet."],                    # final dropped two uhs
    }
    c = metrics.fillers_from_versions(versions)
    assert c == {"um": 1, "uh": 2}
    m = metrics.compute_metrics("So I think cats are great. and also they are quiet.", [], 10, filler_override=c)
    assert m["fillers"]["total"] == 3
