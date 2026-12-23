# título | módulo | aula | texto | exemplo | pergunta | certa | errada | errada
DATA = r"""
Fundamentos da Cibersegurança|Primeiros passos|A tríade CIA|Segurança protege a confidencialidade, a integridade e a disponibilidade da informação.|Um backup testado protege a disponibilidade caso um disco falhe.|O que a integridade garante?|Que o dado não foi alterado indevidamente|Que o sistema é rápido|Que todos podem ler
Segurança da Informação|Gestão de riscos|Ativos, ameaças e riscos|Risco combina a chance de uma ameaça explorar uma vulnerabilidade com o impacto causado.|Liste 3 ativos seus, uma ameaça para cada e um controle.|O que reduz um risco?|Um controle de segurança|Ignorar o ativo|Compartilhar senhas
Redes de Computadores|Base|IP, portas e protocolos|O IP identifica o destino na rede; a porta identifica o serviço. HTTPS usa normalmente a porta 443.|No seu computador, rode: ping 127.0.0.1|Qual a porta padrão do HTTPS?|443|21|25
Linux para Iniciantes|Terminal|Arquivos e permissões|Cada arquivo tem permissões de leitura, escrita e execução para dono, grupo e outros.|touch notas.txt\nchmod 600 notas.txt\nls -l notas.txt|O que faz chmod 600?|Só o dono lê e escreve|Todos podem executar|Apaga o arquivo
Engenharia Social e Prevenção|Golpes|Reconhecendo phishing|Golpistas usam urgência, autoridade e recompensa. Confirme pedidos por um canal conhecido.|Uma mensagem pede sua senha "em 10 minutos": não responda e avise o suporte.|O que fazer diante de um pedido urgente de senha?|Confirmar por canal oficial e não enviar|Enviar rápido|Clicar para conferir
Investigação Digital e OSINT|Ética e método|Fontes abertas|OSINT analisa informações públicas. Exige finalidade legítima, respeito à privacidade e registro das fontes.|Pesquise a sua própria pegada digital e anote o que deveria ser privado.|Qual prática é ética em OSINT?|Ter finalidade legítima e respeitar a privacidade|Invadir contas|Expor dados pessoais
Segurança Web|Aplicações|Evitando injeção de SQL|Entradas do usuário nunca devem ser concatenadas em comandos. Use consultas parametrizadas.|db.execute("SELECT * FROM users WHERE login=?", (login,))|Como prevenir injeção de SQL?|Consultas parametrizadas|Esconder o botão|Usar texto maior
Introdução ao Pentest em laboratórios autorizados|Regras|Autorização e escopo|Pentest só ocorre com autorização por escrito, escopo, prazo e relatório. Pratique apenas em laboratório próprio ou autorizado.|Monte uma máquina virtual isolada e escreva o escopo antes de começar.|Quando é permitido testar um sistema?|Com autorização escrita e dentro do escopo|Quando ele está na internet|Quando não há senha
Proteção de Contas e Sistemas|Contas|Senhas e MFA|Use senhas únicas em um gerenciador, ative MFA e mantenha os sistemas atualizados.|Ative a autenticação por aplicativo no seu e-mail e guarde os códigos de recuperação.|Qual a melhor proteção?|Senha única com MFA|Mesma senha em tudo|Desativar atualizações
"""

def seed(q):
    for line in DATA.strip().split("\n"):
        title, module, lesson, body, example, *quiz = line.split("|")
        cid = q("INSERT INTO courses(title,about) VALUES(?,?)", title, f"Módulo inicial: {module}.")
        q("INSERT INTO lessons(course,module,title,body,example,quiz) VALUES(?,?,?,?,?,?)",
          cid, module, lesson, body, example.replace("\\n", "\n"), "|".join(quiz))
