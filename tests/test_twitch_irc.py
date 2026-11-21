import threading

import pytest

from lance.twitch_irc import GIVEAWAY_WEIGHT, TwitchIRC


class FakeSock:
    """Entrega uma mensagem de chat e depois para a thread."""

    def __init__(self, irc: TwitchIRC, lines: list[bytes]):
        self.irc = irc
        self.lines = list(lines)

    def recv(self, _n: int) -> bytes:
        if self.lines:
            return self.lines.pop(0)
        self.irc.stop.set()
        return b""

    def sendall(self, _data: bytes) -> None:
        pass

    def close(self) -> None:
        pass


def test_mensagem_do_chat_conta_sem_derrubar_a_conexao():
    # No Python 3.13 a Thread guarda um atributo _handle; um metodo com esse nome
    # ficava escondido e cada mensagem derrubava a conexao.
    irc = TwitchIRC("canal", threading.Event())
    irc.connected = True
    # se a conexao cair, para em vez de abrir uma de verdade
    irc._connect = irc.stop.set
    irc._sock = FakeSock(
        irc,
        [
            b":tmi.twitch.tv 001 justinfan12345 :Welcome\r\n",
            b":a!a@a.tmi.twitch.tv PRIVMSG #canal :KEKW que isso\r\n",
            b":b!b@b.tmi.twitch.tv PRIVMSG #canal :oi\r\n",
        ],
    )
    irc.run()
    assert irc.total == 2
    assert irc.last_error == "ConnectionError: conexao fechada pelo servidor"


def _msg(user, text):
    return f":{user}!{user}@{user}.tmi.twitch.tv PRIVMSG #canal :{text}"


def test_mesmo_espectador_repetindo_conta_uma_vez():
    irc = TwitchIRC("canal", threading.Event())
    for _ in range(20):
        irc._on_line(_msg("spammer", "KEKW KEKW"))
    irc._on_line(_msg("outra", "KEKW"))
    irc._on_line(_msg("mais_uma", "kkkkk"))
    assert irc.total == 3  # spammer conta 1, mais duas pessoas
    assert irc.flood_dropped == 19


def test_espectador_volta_a_contar_depois_do_intervalo(monkeypatch):
    import lance.twitch_irc as mod

    clock = [1000.0]
    monkeypatch.setattr(mod.time, "time", lambda: clock[0])
    irc = TwitchIRC("canal", threading.Event())
    irc._on_line(_msg("ana", "oi"))
    clock[0] += 5
    irc._on_line(_msg("ana", "oi"))
    clock[0] += 6  # 11s depois da primeira
    irc._on_line(_msg("ana", "oi"))
    assert irc.total == 2


def test_usuario_com_tags_ircv3():
    from lance.twitch_irc import _user_of

    assert _user_of("@badge-info=;color=#FF0000 :Fulano!fulano@fulano.tmi.twitch.tv") == "fulano"
    assert _user_of(":tmi.twitch.tv") is None


def _weight(irc):
    return sum(b[0] for b in irc.buckets.values())


def test_onda_de_mensagem_igual_vale_menos(monkeypatch):
    import lance.twitch_irc as mod

    clock = [1000.0]
    monkeypatch.setattr(mod.time, "time", lambda: clock[0])
    irc = TwitchIRC("canal", threading.Event())
    for i in range(20):  # streamer pediu "manda W": 20 pessoas em 4s
        irc._on_line(_msg(f"user{i}", "W W W"))
        clock[0] += 0.2
    assert irc.total == 20
    assert irc.wave_messages > 0
    assert _weight(irc) < 12  # cada mensagem da onda vale 0.3


def test_reacao_variada_conta_inteira(monkeypatch):
    import lance.twitch_irc as mod

    clock = [1000.0]
    monkeypatch.setattr(mod.time, "time", lambda: clock[0])
    irc = TwitchIRC("canal", threading.Event())
    falas = ["KKKKKK", "MANO", "que isso", "NAO ACREDITO", "kkkk mano", "LOL", "caraca"]
    for i in range(20):
        irc._on_line(_msg(f"user{i}", falas[i % len(falas)] + f" {i}"))
        clock[0] += 0.2
    assert irc.wave_messages == 0
    assert _weight(irc) == 20


def test_normaliza_mensagens_da_onda():
    from lance.twitch_irc import _normalize

    assert _normalize("W W W!!") == _normalize("w") == "w"
    assert _normalize("") == ""


def test_comando_de_bot_nao_conta():
    irc = TwitchIRC("canal", threading.Event())
    irc._on_line(_msg("ana", "!sorteio"))
    irc._on_line(_msg("bia", "!discord"))
    irc._on_line(_msg("caio", "KKKKK"))
    assert irc.total == 1 and irc.commands_dropped == 2


def test_sorteio_no_chat_enfraquece_o_sinal(monkeypatch):
    import lance.twitch_irc as mod

    clock = [1000.0]
    monkeypatch.setattr(mod.time, "time", lambda: clock[0])
    irc = TwitchIRC("canal", threading.Event())
    falas = ["quero o sorteio", "manda o pix", "participei do sorteio", "eu ganho", "bora"]
    for i in range(10):  # mensagens variadas: nao e onda, mas metade fala de sorteio
        irc._on_line(_msg(f"u{i}", f"{falas[i % len(falas)]} {i}"))
        clock[0] += 1
    assert irc.giveaway_holds == 1
    assert irc.status()["giveaway_active"]
    antes = _weight(irc)

    # 30s depois o chat reage a outra coisa: ainda dentro da pausa, vale menos
    clock[0] += 30
    for i in range(10):
        irc._on_line(_msg(f"r{i}", f"KKKKKK mano {i}"))
    assert _weight(irc) - antes == pytest.approx(10 * GIVEAWAY_WEIGHT)

    # passou a pausa: volta a contar inteiro
    clock[0] += 120
    depois = _weight(irc)
    for i in range(10):
        irc._on_line(_msg(f"s{i}", f"que isso {i}"))
    assert _weight(irc) - depois == pytest.approx(10)


def test_uma_mensagem_de_sorteio_solta_nao_pausa(monkeypatch):
    import lance.twitch_irc as mod

    clock = [1000.0]
    monkeypatch.setattr(mod.time, "time", lambda: clock[0])
    irc = TwitchIRC("canal", threading.Event())
    irc._on_line(_msg("ana", "quando e o proximo sorteio?"))
    for i in range(20):
        irc._on_line(_msg(f"u{i}", f"KKKK {i}"))
        clock[0] += 0.5
    assert irc.giveaway_holds == 0
    assert _weight(irc) == 21
