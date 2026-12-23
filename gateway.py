"""Ponto de integração com a SLYZ Pay.

Sem documentação oficial, não há chamada à gateway: o aluno vê as instruções Pix
cadastradas no plano e o administrador confirma o pagamento manualmente.
A integração futura deve entrar aqui; chaves só em variáveis de ambiente.
"""

def payment_instructions(order, plan):
    return plan["pix"]
