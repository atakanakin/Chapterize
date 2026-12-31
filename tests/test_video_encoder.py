def test_first_working_encoder_wins():
    from chapterize.video.encoder import choose_encoder

    tried = []

    def works(ffmpeg, args):
        tried.append((ffmpeg, args[1]))
        return ffmpeg == "b" and args[1] == "gpu"

    encoders = [["-c:v", "gpu"], ["-c:v", "cpu"]]
    assert choose_encoder(["a", "b"], encoders, works) == ("b", ["-c:v", "gpu"])
    assert tried == [("a", "gpu"), ("b", "gpu")]


def test_software_encoder_is_the_fallback():
    from chapterize.video.encoder import choose_encoder

    encoders = [["-c:v", "gpu"], ["-c:v", "cpu"]]
    chosen = choose_encoder(["a"], encoders, lambda ffmpeg, args: args[1] == "cpu")
    assert chosen == ("a", ["-c:v", "cpu"])


def test_this_machine_has_a_working_encoder():
    from chapterize.video.encoder import encoder_works, get_encoder

    assert encoder_works(*get_encoder())
    assert encoder_works(*get_encoder(light=True))
