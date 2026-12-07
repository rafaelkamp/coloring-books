package com.atelie.colorir;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.ConsoleMessage;
import android.webkit.DownloadListener;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final String TAG = "AtelieColorir";
    private static final String ASSET_VERSION = "1";

    private WebView webView;
    private View loadingOverlay;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
        startPython();
    }

    private void buildUi() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(247, 242, 232));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(247, 242, 232));
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout overlay = new LinearLayout(this);
        overlay.setOrientation(LinearLayout.VERTICAL);
        overlay.setGravity(Gravity.CENTER);
        overlay.setBackgroundColor(Color.rgb(247, 242, 232));

        ProgressBar progress = new ProgressBar(this);
        overlay.addView(progress);

        TextView label = new TextView(this);
        label.setText("Preparando o ateliê...");
        label.setTextColor(Color.rgb(64, 56, 48));
        label.setTextSize(16);
        label.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams labelParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        labelParams.topMargin = dp(18);
        overlay.addView(label, labelParams);

        root.addView(overlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));
        loadingOverlay = overlay;

        setContentView(root);
        configureWebView();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void configureWebView() {
        if (BuildConfig.DEBUG) {
            WebView.setWebContentsDebuggingEnabled(true);
        }
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setSupportMultipleWindows(false);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
                String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
                if (host.equals("127.0.0.1") || host.equals("localhost")) {
                    return false;
                }
                if (scheme.equals("http") || scheme.equals("https")
                        || scheme.equals("mailto") || scheme.equals("tel")) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                    } catch (ActivityNotFoundException ignored) {
                        toast("Não há um aplicativo para abrir este link.");
                    }
                    return true;
                }
                return false;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (loadingOverlay != null) {
                    loadingOverlay.setVisibility(View.GONE);
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    Log.e(TAG, "Falha ao carregar a interface: " + error.getDescription());
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage message) {
                Log.d(TAG, message.message() + " (" + message.lineNumber() + ")");
                return true;
            }
        });

        webView.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition,
                                        String mimeType, long contentLength) {
                startDownload(url, userAgent, contentDisposition, mimeType);
            }
        });
    }

    private void startPython() {
        final String dataDir = new File(getFilesDir(), "atelie").getAbsolutePath();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    extractBundledAssets();
                    if (!Python.isStarted()) {
                        Python.start(new AndroidPlatform(getApplicationContext()));
                    }
                    int port = Python.getInstance()
                            .getModule("atelie_server")
                            .callAttr("start", dataDir)
                            .toInt();
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            String suffix = getIntent().getStringExtra("atelie_path");
                            if (suffix == null || suffix.isEmpty()) {
                                suffix = "/";
                            } else if (!suffix.startsWith("/")) {
                                suffix = "/" + suffix;
                            }
                            webView.loadUrl("http://127.0.0.1:" + port + suffix);
                        }
                    });
                } catch (Throwable error) {
                    Log.e(TAG, "Falha ao iniciar o servidor Python", error);
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            showFatal(error);
                        }
                    });
                }
            }
        }, "atelie-python").start();
    }

    private void extractBundledAssets() throws IOException {
        File runtime = new File(getFilesDir(), "atelie/runtime");
        File marker = new File(runtime, ".assets-v" + ASSET_VERSION);
        if (marker.isFile()) {
            return;
        }
        deleteRecursively(runtime);
        if (!runtime.mkdirs() && !runtime.isDirectory()) {
            throw new IOException("Não foi possível preparar a pasta do ateliê.");
        }
        copyAssetDir("atelie/engine", new File(runtime, "engine"));
        copyAssetDir("atelie/web", new File(runtime, "web"));
        try (FileOutputStream output = new FileOutputStream(marker)) {
            output.write(ASSET_VERSION.getBytes(StandardCharsets.UTF_8));
        }
    }

    private void copyAssetDir(String assetPath, File destination) throws IOException {
        String[] children = getAssets().list(assetPath);
        if (children != null && children.length > 0) {
            if (!destination.exists() && !destination.mkdirs()) {
                throw new IOException("Não foi possível criar " + destination.getName());
            }
            for (String child : children) {
                copyAssetDir(assetPath + "/" + child, new File(destination, child));
            }
            return;
        }
        File parent = destination.getParentFile();
        if (parent != null && !parent.exists() && !parent.mkdirs()) {
            throw new IOException("Não foi possível criar " + parent.getName());
        }
        try (InputStream input = getAssets().open(assetPath);
             OutputStream output = new FileOutputStream(destination)) {
            copy(input, output);
        }
    }

    private static void deleteRecursively(File file) {
        if (file.isDirectory()) {
            File[] children = file.listFiles();
            if (children != null) {
                for (File child : children) {
                    deleteRecursively(child);
                }
            }
        }
        //noinspection ResultOfMethodCallIgnored
        file.delete();
    }

    private void showFatal(Throwable error) {
        if (isFinishing()) {
            return;
        }
        String message = error.getMessage();
        if (message == null || message.trim().isEmpty()) {
            message = error.getClass().getSimpleName();
        }
        new AlertDialog.Builder(this)
                .setTitle("Não foi possível iniciar o ateliê")
                .setMessage(message + "\n\nFeche e abra o aplicativo novamente.")
                .setPositiveButton("Fechar", (dialog, which) -> finish())
                .setCancelable(false)
                .show();
    }

    private void toast(final String message) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(MainActivity.this, message, Toast.LENGTH_LONG).show();
            }
        });
    }

    private void startDownload(final String url, final String userAgent,
                               final String contentDisposition, final String mimeType) {
        toast("Baixando arquivo...");
        io.execute(new Runnable() {
            @Override
            public void run() {
                HttpURLConnection connection = null;
                try {
                    URL target = new URL(url);
                    connection = (HttpURLConnection) target.openConnection();
                    connection.setConnectTimeout(15000);
                    connection.setReadTimeout(180000);
                    if (userAgent != null && !userAgent.isEmpty()) {
                        connection.setRequestProperty("User-Agent", userAgent);
                    }
                    connection.connect();
                    int code = connection.getResponseCode();
                    if (code != HttpURLConnection.HTTP_OK) {
                        throw new IOException("HTTP " + code);
                    }

                    String disposition = connection.getHeaderField("Content-Disposition");
                    if (disposition == null || disposition.trim().isEmpty()) {
                        disposition = contentDisposition;
                    }
                    String mime = connection.getContentType();
                    if (mime == null || mime.isEmpty()
                            || mime.startsWith("application/octet-stream")) {
                        mime = mimeType;
                    }

                    String name = filenameFromDisposition(disposition);
                    if (name == null || name.isEmpty()) {
                        name = "atelie-" + new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US)
                                .format(new Date()) + extensionForMime(mime);
                    }
                    name = sanitizeFilename(name);
                    if (mime == null || mime.isEmpty() || mime.startsWith("application/octet-stream")) {
                        mime = mimeFromFilename(name);
                    }

                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                        saveToMediaStore(connection, name, mime);
                    } else {
                        saveToAppDownloads(connection, name);
                    }
                } catch (Exception error) {
                    Log.e(TAG, "Download falhou", error);
                    toast("Não foi possível baixar o arquivo: " + error.getMessage());
                } finally {
                    if (connection != null) {
                        connection.disconnect();
                    }
                }
            }
        });
    }

    private void saveToMediaStore(HttpURLConnection connection, String name, String mime)
            throws IOException {
        ContentResolver resolver = getContentResolver();
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        values.put(MediaStore.MediaColumns.MIME_TYPE, mime);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH,
                Environment.DIRECTORY_DOWNLOADS + "/Atelie de Colorir");
        values.put(MediaStore.MediaColumns.IS_PENDING, 1);

        Uri item = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (item == null) {
            throw new IOException("Não foi possível criar o arquivo em Downloads.");
        }

        try (InputStream input = connection.getInputStream();
             OutputStream output = resolver.openOutputStream(item)) {
            if (output == null) {
                throw new IOException("Não foi possível abrir o arquivo de destino.");
            }
            copy(input, output);
        } catch (Exception error) {
            resolver.delete(item, null, null);
            throw error;
        }

        ContentValues done = new ContentValues();
        done.put(MediaStore.MediaColumns.IS_PENDING, 0);
        resolver.update(item, done, null, null);

        final Uri finished = item;
        final String finalMime = mime;
        final String finalName = name;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(MainActivity.this,
                        "Salvo em Downloads/Atelie de Colorir/" + finalName,
                        Toast.LENGTH_LONG).show();
                if (finalMime.equals("application/pdf") || finalMime.startsWith("image/")) {
                    openDownloadedFile(finished, finalMime);
                }
            }
        });
    }

    private void saveToAppDownloads(HttpURLConnection connection, String name) throws IOException {
        File dir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        if (dir == null) {
            dir = new File(getFilesDir(), "downloads");
        }
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException("Não foi possível criar a pasta de downloads.");
        }
        File target = new File(dir, name);
        try (InputStream input = connection.getInputStream();
             OutputStream output = new FileOutputStream(target)) {
            copy(input, output);
        }
        final String path = target.getAbsolutePath();
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                Toast.makeText(MainActivity.this,
                        "Arquivo salvo em " + path,
                        Toast.LENGTH_LONG).show();
            }
        });
    }

    private void openDownloadedFile(Uri uri, String mime) {
        boolean canPreview = mime != null
                && (mime.equals("application/pdf") || mime.startsWith("image/"));
        if (!canPreview) {
            toast("Arquivo salvo em Downloads/Atelie de Colorir.");
            return;
        }
        Intent view = new Intent(Intent.ACTION_VIEW);
        view.setDataAndType(uri, mime);
        view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivity(view);
        } catch (ActivityNotFoundException ignored) {
            toast("O arquivo foi salvo em Downloads/Atelie de Colorir.");
        }
    }

    private static void copy(InputStream input, OutputStream output) throws IOException {
        byte[] buffer = new byte[64 * 1024];
        int read;
        while ((read = input.read(buffer)) != -1) {
            output.write(buffer, 0, read);
        }
    }

    private static String filenameFromDisposition(String header) {
        if (header == null) {
            return null;
        }
        String[] parts = header.split(";");
        for (String part : parts) {
            String trimmed = part.trim();
            if (trimmed.toLowerCase(Locale.ROOT).startsWith("filename*=")) {
                String value = trimmed.substring("filename*=".length()).trim();
                int quote = value.indexOf("''");
                if (quote >= 0) {
                    value = value.substring(quote + 2);
                }
                try {
                    return URLDecoder.decode(value, StandardCharsets.UTF_8.name());
                } catch (Exception ignored) {
                    return value;
                }
            }
        }
        for (String part : parts) {
            String trimmed = part.trim();
            if (trimmed.toLowerCase(Locale.ROOT).startsWith("filename=")) {
                String value = trimmed.substring("filename=".length()).trim();
                if (value.startsWith("\"") && value.endsWith("\"") && value.length() >= 2) {
                    value = value.substring(1, value.length() - 1);
                }
                return value;
            }
        }
        return null;
    }

    private static String sanitizeFilename(String name) {
        String clean = name.replaceAll("[\\\\/:*?\"<>|\\r\\n]", "-").trim();
        clean = clean.replaceAll("-+", "-");
        if (clean.isEmpty()) {
            clean = "atelie-download";
        }
        if (clean.length() > 120) {
            String extension = extensionForMime(mimeFromFilename(clean));
            int keep = Math.max(1, 120 - extension.length());
            clean = clean.substring(0, keep) + extension;
        }
        return clean;
    }

    private static String extensionForMime(String mime) {
        if (mime == null) {
            return ".bin";
        }
        switch (mime.toLowerCase(Locale.ROOT)) {
            case "application/pdf":
                return ".pdf";
            case "application/zip":
                return ".zip";
            case "image/png":
                return ".png";
            case "image/jpeg":
                return ".jpg";
            case "text/plain":
                return ".txt";
            default:
                return ".bin";
        }
    }

    private static String mimeFromFilename(String name) {
        String lower = name == null ? "" : name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".pdf")) return "application/pdf";
        if (lower.endsWith(".zip")) return "application/zip";
        if (lower.endsWith(".png")) return "image/png";
        if (lower.endsWith(".jpg") || lower.endsWith(".jpeg")) return "image/jpeg";
        if (lower.endsWith(".txt")) return "text/plain";
        return "application/octet-stream";
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        if (webView != null) {
            webView.loadUrl("about:blank");
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }
}
