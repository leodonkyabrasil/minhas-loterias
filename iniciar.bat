@echo off
cd /d "%~dp0"
rem Abre o aplicativo Minhas Loterias no navegador, sem janela preta.

where pyw >nul 2>nul && ( start "" pyw -3 "%~dp0app.py" & exit /b 0 )
where pythonw >nul 2>nul && ( start "" pythonw "%~dp0app.py" & exit /b 0 )
where py >nul 2>nul && ( start "Minhas Loterias" /min py -3 "%~dp0app.py" & exit /b 0 )
where python >nul 2>nul && ( start "Minhas Loterias" /min python "%~dp0app.py" & exit /b 0 )

echo.
echo  Python nao encontrado neste computador.
echo  1. Baixe em https://www.python.org/downloads/
echo  2. Na instalacao, marque "Add Python to PATH".
echo  3. Depois, de dois cliques neste arquivo de novo.
echo.
pause
