# Ateliê de Colorir para Android

Aplicativo Android autossuficiente para criar livros de colorir e livros com história **sem PHP, sem Apache e sem internet obrigatória**. A interface é a mesma do projeto web, carregada em uma `WebView`, e todo o motor de geração roda dentro do próprio aparelho com Python embutido via [Chaquopy](https://chaquo.com/chaquopy/).

O APK não depende de hospedagem externa: o Python, o Pillow, as fontes e os arquivos do site viajam dentro do aplicativo.

## Como funciona

1. Na primeira abertura, o `MainActivity` extrai `assets/atelie/engine` e `assets/atelie/web` para `files/atelie/runtime/`.
2. O Python é iniciado e sobe um servidor HTTP em `127.0.0.1`, em uma porta livre escolhida pelo sistema.
3. A `WebView` abre `http://127.0.0.1:<porta>/` e usa o mesmo CSS/JS do projeto web.
4. O backend em `atelie_server.py` responde às mesmas rotas do PHP (`index.php`, `create.php`, `book.php`, `api.php`, `media.php`, `download.php`, `settings.php`).
5. Os trabalhos de geração rodam em segundo plano e a página acompanha o progresso por polling, como no navegador.
6. Os downloads passam pelo `DownloadListener`: no Android 10+ vão para **Downloads/Atelie de Colorir**; em versões anteriores, para a pasta privada de downloads do app.

O motor usa Pillow para desenhar as páginas, compor as capas e montar o PDF. As fontes DejaVu Serif/Sans vão empacotadas em `assets/atelie/engine/fonts/`, então o texto com acentos funciona sem depender das fontes do sistema.

## Requisitos de build

- **JDK 17** (o projeto compila com Java 17).
- **Android SDK** com Platform 35 e Build Tools instalados.
- **Gradle 8.11.1** — o wrapper já está incluído em `android/`.
- **Python 3.12** em `C:\Python312\python.exe` para o Chaquopy empacotar o Pillow. Esse Python é usado só no build; o app leva o próprio interpretador.
- Internet no primeiro build para baixar dependências do Gradle, do Android e os wheels do Chaquopy.

## Build do APK debug

No PowerShell:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17'
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME

cd C:\xampp\htdocs\coloring-books\android
.\gradlew.bat :app:assembleDebug
```

O APK sai em:

```
android\app\build\outputs\apk\debug\app-debug.apk
```

Para gerar uma versão de distribuição, configure a assinatura em `app/build.gradle` e rode:

```powershell
.\gradlew.bat :app:assembleRelease
```

> O projeto usa o espelho `maven.aliyun.com/repository/google` apenas para os grupos do Google/AndroidX, porque o Maven Google nem sempre está acessível. O restante vem do Maven Central.

## Instalar e testar

Com um emulador ou aparelho conectado:

```powershell
adb install -r android\app\build\outputs\apk\debug\app-debug.apk
adb shell am start -n com.atelie.colorir/.MainActivity
```

Na primeira execução o app extrai os assets e inicia o Python; isso pode levar alguns segundos. A tela "Preparando o ateliê..." desaparece quando a interface carrega.

### Depuração

Builds **debug** habilitam a depuração da WebView. Para inspecionar a interface:

```powershell
adb forward tcp:9222 localabstract:webview_devtools_remote_$(adb shell pidof com.atelie.colorir)
```

Depois abra `http://127.0.0.1:9222/json` ou use o Chrome DevTools.

Para abrir uma rota específica ao iniciar (útil em testes automatizados):

```powershell
adb shell am start -n com.atelie.colorir/.MainActivity --es atelie_path "book.php?id=b0000000000000000"
```

## Estrutura do projeto Android

```
android/
  app/src/main/java/com/atelie/colorir/MainActivity.java   WebView, Python, downloads
  app/src/main/python/atelie_server.py                     servidor HTTP local
  app/src/main/python/atelie_app/                          storage, jobs, telas e helpers
  app/src/main/python/requests.py                          shim de requests via urllib
  app/src/main/assets/atelie/engine/                       motor Python + fontes + temas
  app/src/main/assets/atelie/web/                          CSS, JS e prévias dos temas
  app/build.gradle                                         Chaquopy, Pillow, ABIs e SDK
```

### Rotas atendidas pelo servidor local

| Rota | Função |
|------|--------|
| `/` e `/index.php` | biblioteca de livros |
| `/create.php` | formulário de criação |
| `/book.php?id=...` | progresso, história e downloads |
| `/settings.php` | preferências, chaves e diagnóstico |
| `/api.php` | status, cancelar, regenerar, capa, PDF, retomar, excluir e gerar história |
| `/media.php` | miniaturas e páginas com validação de caminho |
| `/download.php` | PDF, capas, roteiro e ZIP |
| `/assets/*` | CSS, JS e imagens dos temas |

## Atualizar o conteúdo embarcado

O motor e o site ficam em `assets/atelie/`. Para atualizar:

1. Faça as alterações no `engine/` e no `assets/` da raiz do projeto web.
2. Copie novamente para `android/app/src/main/assets/atelie/`, sem `__pycache__`.
3. Aumente `ASSET_VERSION` em `MainActivity.java` para que o app extraia os arquivos novos na próxima abertura.
4. Rebuild do APK.

## Limitações conhecidas

- **ABIs:** `arm64-v8a` e `x86_64`. O Python 3.12 do Chaquopy não tem build 32-bit, então aparelhos antigos de 32 bits não são suportados.
- **Android mínimo:** 7.0 (API 24).
- **Internet:** o motor local funciona offline; os provedores de IA (Pollinations, AI Horde, Hugging Face, Replicate) precisam de rede e, alguns, de chave em **Ajustes**.
- **Desempenho:** livros grandes em 8,5 × 11" usam bastante memória e armazenamento. A geração roda em segundo plano, mas o tempo depende do aparelho.
- **Publicação:** o APK debug é para testes. Para distribuir, gere um release assinado.

## Por que não usar hospedagem externa

Serviços gratuitos como o InfinityFree suportam apenas PHP, sem execução de Python nem bibliotecas de imagem. O motor de geração não roda neles, e o APK continuaria dependendo de um servidor externo. Com o Chaquopy, o app é realmente offline e autossuficiente — que é o objetivo do projeto Android.
