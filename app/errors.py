"""Erro de regra de negócio: vira uma resposta JSON {"detail": "mensagem em português"}."""


class ErroNegocio(Exception):
    def __init__(self, status: int, mensagem: str, **extras):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem
        self.extras = extras
