# Stop isolated JAI AI Technical Voice Tutor processes on ports 8005 and 3005
foreach ($port in 8005, 3005) {
    $conns = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($conns) {
        $pids = $conns | Select-Object -ExpandProperty OwningProcess -Unique
        foreach ($procId in $pids) {
            Write-Host "Stopping PID $procId on port $port" -ForegroundColor Yellow
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        }
    } else {
        Write-Host "No process listening on port $port" -ForegroundColor Gray
    }
}
Write-Host "JAI AI Tutor stopped." -ForegroundColor Green
