# Serves this project to your own browser only, at http://127.0.0.1:8123/tests/
# index.html runs every test. live.html is the real interface on the real system code, with a pretend computer below it.
$root = Split-Path -Parent $PSScriptRoot
$types = @{ '.html' = 'text/html; charset=utf-8'; '.css' = 'text/css'; '.js' = 'text/javascript; charset=utf-8'; '.py' = 'text/plain; charset=utf-8' }
$http = New-Object Net.HttpListener
$http.Prefixes.Add('http://127.0.0.1:8123/')
$http.Start()
Write-Output 'Ready: http://127.0.0.1:8123/tests/'
while ($http.IsListening) {
    $c = $http.GetContext()
    try {
        $path = [Uri]::UnescapeDataString($c.Request.Url.AbsolutePath)
        if ($path.EndsWith('/')) { $path += 'index.html' }
        $file = [IO.Path]::GetFullPath((Join-Path $root $path.TrimStart('/')))
        if ($file.StartsWith($root + '\') -and (Test-Path -LiteralPath $file -PathType Leaf)) {
            $data = [IO.File]::ReadAllBytes($file)
            $type = $types[[IO.Path]::GetExtension($file)]
            if ($type) { $c.Response.ContentType = $type }
            $c.Response.Headers.Add('Cache-Control', 'no-store')
            $c.Response.OutputStream.Write($data, 0, $data.Length)
        } else { $c.Response.StatusCode = 404 }
    } catch { $c.Response.StatusCode = 500 }
    $c.Response.Close()
}
