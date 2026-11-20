import threading

from lance.twitch_irc import TwitchIRC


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
