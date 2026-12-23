# SLYZ Academy
Requer Python 3.9+ (com OpenSSL). Não há dependências para instalar.

## Executar
Linux/macOS:

    ADMIN_PASSWORD='troque-por-uma-senha-forte' python3 app.py

Windows (PowerShell):

    $env:ADMIN_PASSWORD='troque-por-uma-senha-forte'; python app.py

Abra http://127.0.0.1:8000 e entre com o usuário `admin`. Teste: `python3 test.py`.

## Configuração (variáveis de ambiente)
- `ADMIN_USER`, `ADMIN_PASSWORD`: usados só na criação do primeiro administrador.
- `DB_PATH`: arquivo SQLite (padrão `slyz.db`).
- `HOST`, `PORT`: endereço (padrão `127.0.0.1:8000`).
- `COOKIE_SECURE=1`: obrigatório em produção com HTTPS.
- `TRUST_PROXY=1`: somente atrás de um proxy que preencha `X-Forwarded-For`.

## Publicar no Render (sem usar seu computador para manter o site)
1. Crie um repositório **privado** no GitHub e envie todos os arquivos desta pasta (na raiz).
2. No Render, escolha New > Blueprint e selecione o repositório; o `render.yaml` configura tudo.
3. Informe `ADMIN_PASSWORD` (10 caracteres ou mais) e confirme. O plano e o disco são pagos: confira os valores antes.
4. Abra o endereço `onrender.com` gerado e entre como `admin`.

Os dados ficam no disco persistente (`/var/data`). Faça cópias periódicas.

## Administrar alunos e pagamentos
1. Em Administração > Novo plano, informe preço, dias e as instruções Pix.
2. O aluno acessa o seu link, escolhe o plano e recebe o número do pedido.
3. Confira o Pix na SLYZ Pay. Clique em Aprovar (ou Recusar).
4. Envie o código exibido **somente ao e-mail do pedido**. O site não envia e-mails.
5. O aluno ativa o código, cria a senha e depois entra com e-mail e senha.

- A validade conta a partir da geração do código; é o prazo para ativar e de acesso.
- Renovação ou senha esquecida: gere outro código; ao ativar, o aluno define nova senha.
- Revogar um código retira o acesso que ele dá. Bloquear o aluno impede qualquer acesso.
- Alunos criados manualmente também precisam ativar um código.

## Configurar a SLYZ Pay
Hoje não há integração automática: coloque no plano a chave, o Pix copia e cola ou o link de cobrança gerado por você. Para integrar, envie a documentação oficial (autenticação, criação de cobrança Pix, consulta de status, webhooks e sua assinatura, ambiente de testes). Nunca envie chaves reais. O código entrará em `gateway.py`.

## Limites
Indicado para turmas pequenas. Para uso grande, migre para PostgreSQL e um servidor de aplicação.
