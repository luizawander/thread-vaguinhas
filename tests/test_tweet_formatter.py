from vagas.models import JobLevel, WorkMode
from vagas.tweet_formatter import (
    TWEET_MAX_LEN,
    extract_brazil_state,
    format_tweet,
    pack_thread_tweets,
    twitter_char_length,
)


def test_twitter_char_length_counts_url_as_23():
    url = "https://www.linkedin.com/jobs/view/412345678901234567890"
    text = f"Vaga: {url}"
    assert twitter_char_length(text) == len("Vaga: ") + 23


def test_extract_brazil_state_from_various_locations():
    assert extract_brazil_state("São Paulo, SP, Brazil") == "SP"
    assert extract_brazil_state("Belo Horizonte e Região") == "MG"
    assert extract_brazil_state("Curitiba, Paraná, Brasil") == "PR"
    assert extract_brazil_state("Maringá/PR") == "PR"
    assert extract_brazil_state("Brasil", "Analista Híbrido - BH") == "MG"
    assert extract_brazil_state("Brasil") == ""


def test_format_tweet_matches_clean_thread_pattern():
    # Presencial com estado (sem cidade e sem emoji)
    t_pres = format_tweet(
        title="Analista de TI Júnior - Desenvolvedor",
        company="Sicoob UniMais Rio",
        location="Rio de Janeiro, RJ",
        level=JobLevel.JUNIOR,
        work_mode=WorkMode.PRESENCIAL,
        url="https://www.linkedin.com/jobs/view/4263",
    )
    assert t_pres == (
        "Sicoob UniMais Rio\n"
        "Analista de TI Júnior - Desenvolvedor - Presencial - RJ\n"
        "https://www.linkedin.com/jobs/view/4263"
    )

    # Remoto: NÃO deve mencionar o estado
    t_rem = format_tweet(
        title="Pessoa Analista de Dados Júnior",
        company="AMcom",
        location="São Paulo, SP",
        level=JobLevel.JUNIOR,
        work_mode=WorkMode.REMOTO,
        url="https://amcom.inhire.app/vagas/123",
    )
    assert t_rem == (
        "AMcom\n"
        "Pessoa Analista de Dados Júnior - Remoto\n"
        "https://amcom.inhire.app/vagas/123"
    )
    assert "SP" not in t_rem


def test_format_tweet_stays_within_280_chars_even_for_long_titles():
    tweet = format_tweet(
        title="Estágio em Engenharia de Software Fullstack com foco em Microsserviços Cloud Native e Observabilidade Distribuída" * 3,
        company="Empresa de Tecnologia Muito Grande do Brasil LTDA",
        location="São Paulo, São Paulo, Brasil (Híbrido)",
        level=JobLevel.ESTAGIO,
        work_mode=WorkMode.HIBRIDO,
        url="https://www.linkedin.com/jobs/view/4198765432",
    )
    assert twitter_char_length(tweet) <= TWEET_MAX_LEN
    assert "https://www.linkedin.com/jobs/view/4198765432" in tweet
    assert "Híbrido - SP" in tweet


def test_pack_thread_tweets_groups_multiple_jobs_within_280():
    blocks = [
        f"Empresa {i}\nDev Júnior - Remoto\nhttps://www.linkedin.com/jobs/view/{1000 + i}"
        for i in range(5)
    ]
    tweets = pack_thread_tweets(blocks)
    assert len(tweets) == 2  # ~3 vagas no primeiro tweet, ~2 no segundo
    for tw in tweets:
        assert twitter_char_length(tw) <= TWEET_MAX_LEN
