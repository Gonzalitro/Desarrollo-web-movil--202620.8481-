$dir = $PSScriptRoot

Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='[8001] Clients Service'; cd '$dir'; py -m uvicorn clients.main_clients:app --port 8001"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='[8002] Inventory Service'; cd '$dir'; py -m uvicorn inventory.main_inventory:app --port 8002"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='[8003] Orders Service'; cd '$dir'; py -m uvicorn orders.main_orders:app --port 8003"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='[8004] Payments Service'; cd '$dir'; py -m uvicorn payments.main_payments:app --port 8004"

Start-Sleep -Seconds 2
Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='[8000] API Gateway & GraphQL'; cd '$dir'; py -m uvicorn Main:app --port 8000"

Start-Sleep -Seconds 3
Write-Host "`nVerificando los 5 servicios independientes..." -ForegroundColor Cyan
foreach ($puerto in 8000, 8001, 8002, 8003, 8004) {
    $ok = Test-NetConnection localhost -Port $puerto -InformationLevel Quiet
    Write-Host "Puerto $puerto -> Activo: $ok"
}