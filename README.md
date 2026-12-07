# Ateliê de Colorir

Uma adaptação em português do projeto [ElliottSax/coloring-books](https://github.com/ElliottSax/coloring-books), transformada em uma aplicação web local amigável para criar, visualizar e baixar livros de colorir prontos para imprimir.

A interface roda no XAMPP (PHP + Apache). A geração das páginas, das capas e do PDF fica a cargo de um motor em Python executado em segundo plano, com acompanhamento de progresso em tempo real.

## O que você pode fazer

- Escolher entre **17 temas** ilustrados, de mandalas e flores a oceanos, Natal e arte japonesa.
- Escolher entre dois tipos de livro:
  - **Desenhos para colorir** — páginas soltas com o tema escolhido.
  - **Livro com história** — cada página tem o texto do conto e a ilustração que combina com ele.
- Escolher o formato: **8,5 × 11"**, **8 × 10"**, **6 × 9"** ou **8,25 × 8,25"**.
- Criar de **4 a 60 desenhos** por livro, com três estilos de traço.
- Usar o **motor local** (instantâneo, offline, sem marca d'água) ou conectar provedores de IA.
- Gerar **capa frontal** e **capa completa para KDP** (contracapa + lombada).
- Baixar o **PDF em 300 DPI**, as capas em PNG e um **ZIP** com todas as páginas.
- Acompanhar cada página sendo criada, cancelar e continuar de onde parou.
- Regenerar uma página individual, trocar a capa ou remontar o PDF.

## Requisitos

- **XAMPP** com Apache e PHP 8.1 ou superior.
- Extensões PHP: `gd`, `curl`, `zip`, `fileinfo` e `mbstring` (já vêm no XAMPP padrão).
- **Python 3.10+** com as bibliotecas listadas em `requirements.txt`.
- Windows é o ambiente de referência (o projeto usa a fonte Georgia e o comando `start /B` para segundo plano).

Instale as dependências do Python:

```bash
C:\Python312\python.exe -m pip install -r requirements.txt
```

## Instalação

1. Coloque a pasta do projeto em `C:\xampp\htdocs\coloring-books`.
2. Abra o `config.php` e confira o caminho do Python:

   ```php
   const PYTHON_BIN = 'C:\\Python312\\python.exe';
   ```

3. Inicie o Apache pelo painel do XAMPP.
4. Acesse [http://localhost/coloring-books](http://localhost/coloring-books).

As pastas de trabalho são criadas automaticamente em `data/`. Se o Windows bloquear a escrita, verifique as permissões de `data/books`, `data/jobs` e `data/tmp`.

## Como usar

1. Clique em **Criar livro**.
2. Escolha o tipo de livro: **Desenhos para colorir** ou **Livro com história**.
3. Escolha o tema, o título, o formato e a quantidade de desenhos.
4. Escolha como gerar:
   - **Padrões locais** — recomendado para começar; não usa internet.
   - **Pollinations grátis** — arte generativa gratuita, com limite de velocidade.
   - **AI Horde** — fila colaborativa gratuita, mais lenta.
   - **Pollinations com chave**, **Hugging Face** ou **Replicate** — exigem chave configurada em **Ajustes**.
5. Clique em **Criar meu livro** e acompanhe o progresso.
6. Ao final, baixe o PDF, as capas e o pacote completo na página do livro.

## Livro com história

Neste modo cada página do livro traz **o texto do conto em cima e a ilustração embaixo**, formando um livro de leitura e colorir. A última página do PDF traz a **mensagem educativa do conto**.

### O roteiro

O roteiro segue um formato simples:

```
O Reino do Arco-Íris e a Estrela Perdida
Um conto de fadas mágico sobre amizade, coragem e bondade.

Página 1
Texto da história:
Era uma vez, em um reino encantado, uma pequena princesa chamada Lila...

Notas de ilustração:
Princesa Lila sorrindo diante de seu castelo, com flores e borboletas.

Fim!

Mensagem educativa do conto
A verdadeira magia está em ajudar os outros, cultivar amizades e tratar todos com carinho.
```

- **Texto da história** — de 10 a 20 palavras por página, para caber na faixa de texto.
- **Notas de ilustração** — uma frase curta que descreve o desenho da página.

O botão **Usar o exemplo** coloca um roteiro completo no campo, e **Ver o modelo de roteiro** mostra o prompt pronto para você pedir a história a qualquer assistente de IA e colar o resultado aqui.

### Três caminhos para chegar na história

| Caminho | Como funciona |
|---------|---------------|
| **Roteiro pronto** | Você cola o roteiro no campo; a quantidade de páginas do livro é a contagem de "Página X". |
| **Criar história com IA** | Você escreve um pedido (por exemplo, "uma menina que-planta uma luz no jardim"); o ateliê escreve o conto no formato acima e o coloca no campo para você editar. |
| **Conto do acervo** | Sem internet e sem chave, o ateliê escolhe um conto pronto (reino, floresta, mar ou espaço) combinado com o seu pedido. |

Depois de pronta, a história aparece na página do livro, com o texto de cada página, a nota de ilustração e a mensagem educativa.

### Desenhos no modo história

- **Com IA:** o pedido enviado ao provedor de imagem é montado a partir da nota de ilustração da página, mantendo os personagens e o clima do livro.
- **Com o motor local:** cada nota vira uma cena em linha desenhada pelo módulo `engine/scenes.py` (castelo, princesa, coelhinho, dragão, fada, baleia, casa e mais de 25 elementos). É instantâneo e funciona offline.
- As páginas com texto ficam em `images/`; os **desenhos sem texto** também ficam em `desenhos/`, para quem quiser colorir limpo.

> O modo local desenha cenas simples a partir das palavras da nota. Para ilustrações mais detalhadas e com a arte de um ilustrador de verdade, use um provedor de IA.

## Formatos e arquivos

Cada livro é salvo em `data/books/<id>/`:

```
book.json          metadados do livro
livro.pdf          PDF pronto para impressão
capa.png           capa frontal
capa_para_capa.png capa completa (frente + lombada + contracapa)
images/            páginas em PNG, 300 DPI
thumbs/            miniaturas usadas na interface
desenhos/          só nos livros com história: desenhos sem o texto
roteiro.txt        só nos livros com história: o roteiro em texto puro
```

O ZIP baixado inclui as páginas, o PDF, as capas e um `LEIA-ME.txt` com dicas de impressão. Nos livros com história ele inclui também a pasta `desenhos/` (sem texto) e o `roteiro.txt`.

### Especificações KDP

- Resolução: 300 DPI.
- Sangria da capa completa: 0,125" em cada lado.
- Lombada: `páginas × 0,002252"` (mínimo de 79 páginas para texto na lombada).
- Os desenhos ocupam uma página inteira; o verso fica em branco para evitar vazamento de tinta.

## Modos de geração e limites

| Modo | Custo | Observações |
|------|-------|-------------|
| Padrões locais | Grátis | Gerado no seu PC, offline e sem marca d'água. |
| Pollinations grátis | Grátis | Limite de aproximadamente uma imagem a cada 45 s; a arte pode incluir marca d'água. |
| AI Horde | Grátis | Fila anônima; pode levar alguns minutos por página. |
| Pollinations com chave | Conforme o serviço | Requer chave da Pollinations. |
| Hugging Face | Conforme o serviço | Requer token com acesso à Inference API de imagens. |
| Replicate | Pago por uso | Requer token da Replicate. |

Se a IA falhar e a opção **Usar o motor local se a IA falhar** estiver marcada, a página é concluída com o gerador local. Assim o livro nunca fica pela metade por causa de uma fila ou limite externo.

> **Antes de publicar na Amazon KDP:** confira os termos de uso e a licença comercial do provedor de imagens escolhido. O modo local é gerado inteiramente no seu computador, mas não substitui uma revisão das regras da plataforma de publicação.

## Privacidade e chaves de API

- Os livros, as imagens e o PDF ficam em `data/`, no seu computador.
- As chaves de API ficam em `data/settings.json` e não passam pelo servidor do Ateliê — apenas pelo serviço de imagens escolhido.
- A pasta `data/` e a pasta `engine/` são protegidas por `.htaccess` contra acesso direto pelo navegador.
- Este é um aplicativo local de usuário único. Se for expor na rede, adicione autenticação e HTTPS antes.

## Aplicativo Android

O projeto também pode ser instalado como **APK**, sem XAMPP e sem internet. O app leva o motor Python embutido (Chaquopy + Pillow), roda um servidor local em `127.0.0.1` e mostra a mesma interface em uma `WebView`. Os livros ficam no armazenamento privado do aparelho e os downloads vão para **Downloads/Atelie de Colorir**.

O código, o passo a passo do build e as limitações estão em [`android/README.md`](android/README.md).

```powershell
cd android
.\gradlew.bat :app:assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

## Estrutura do projeto

```
config.php              configuração geral e caminho do Python
index.php               biblioteca de livros
create.php              formulário de criação
book.php                detalhes, progresso e downloads
settings.php            preferências e chaves de API
api.php                 ações assíncronas (status, cancelar, regenerar...)
download.php            PDF, capas e ZIP
media.php               entrega segura de imagens
lib/                    bootstrap, armazenamento e processos
partials/               cabeçalho e rodapé
assets/                 CSS, JS e prévias dos temas
engine/
  worker.py             orquestrador dos trabalhos
  procedural.py         gerador local de desenhos
  lineart.py            conversão de arte em linha
  providers.py          integrações com IA (imagem e texto)
  story.py              roteiro, prompt da história e histórias prontas
  scenes.py             cenas em linha dos livros com história
  story_template.json   modelo de roteiro e exemplo compartilhados
  cover.py              capas e capa completa KDP
  pdf.py                montagem do PDF
  themes.json           catálogo de temas
  fonts/                fontes DejaVu empacotadas para o APK
android/                projeto Android (WebView + Python via Chaquopy)
data/                   livros, trabalhos, ajustes e temporários
```

## Como funciona

1. O PHP cria um pedido em `data/jobs/<id>/job.json` e inicia o `worker.py` em segundo plano.
2. O worker grava `status.json` de forma atômica a cada etapa e atualiza `book.json` ao concluir cada página.
3. A interface consulta `api.php?action=status` a cada poucos segundos e atualiza o progresso sem recarregar.
4. Ao final, o worker monta a capa, o PDF e as miniaturas. O ZIP é criado sob demanda no PHP.

## Solução de problemas

**A geração não começa**
- Confira o caminho do Python em `config.php`.
- Teste no prompt: `C:\Python312\python.exe -c "import PIL, cv2, reportlab, requests; print('ok')"`.
- Veja os detalhes em **Ajustes → Diagnóstico** e os logs em `data/jobs/<id>/worker.log`.

**A página ficou parada em “Na fila”**
- Provedores gratuitos podem demorar. O botão **Continuar de onde parou** aparece se o processo for interrompido.
- Se o computador reiniciou no meio, abra o livro e retome a geração.

**Erro de permissão em `data/`**
- Dê permissão de escrita ao usuário do Apache ou mantenha o XAMPP em uma pasta acessível.

**A capa ou o PDF precisa ser refeito**
- Na página do livro, use **Nova capa** ou **Remontar PDF**. As páginas existentes são preservadas.

**O roteiro não foi reconhecido**
- O formato é `Página 1`, `Texto da história:` e `Notas de ilustração:`. O número da página é lido direto do texto, então o título pode ser qualquer um.
- Se você colou o texto de uma IA, confira se ela não trocou "Página" por "Pág." ou "Cena".

**A história com IA demorou ou falhou**
- O botão **Criar história com IA** usa o modo de geração que está selecionado no formulário. Com **Padrões locais** o ateliê escolhe um conto do acervo, sem internet.
- Provedores gratuitos de texto podem estar lentos. Nesse caso, cole um roteiro pronto — o livro sai do mesmo jeito.

**Quero limpar tudo**
- Apague o conteúdo de `data/books`, `data/jobs` e `data/tmp`. Mantenha os arquivos `.htaccess`.

## Créditos

- Projeto original: [ElliottSax/coloring-books](https://github.com/ElliottSax/coloring-books).
- Esta adaptação reorganiza o motor original em uma interface web em português, adiciona o gerador local procedural, capas KDP completas, acompanhamento em tempo real e um fluxo de criação guiado.

Feito para quem gosta de criar, colorir e presentear. ✿
