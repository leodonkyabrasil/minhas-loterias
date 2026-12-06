@echo off
chcp 65001 >nul
title Enviar Minhas Loterias para o GitHub
cd /d "%~dp0"
set "REPO=https://github.com/leodonkyabrasil/minhas-loterias.git"

echo ============================================
echo   Enviar Minhas Loterias para o GitHub
echo ============================================
echo.

where git >nul 2>nul
if errorlevel 1 (
  echo Git nao encontrado. Instale com:  winget install --id Git.Git -e
  echo Depois feche e abra este arquivo de novo.
  pause
  exit /b
)

rem protege os dados pessoais: garante dados/ e __pycache__/ no .gitignore
if not exist ".gitignore" (echo dados/& echo __pycache__/& echo *.pyc)> .gitignore
findstr /x /c:"dados/" .gitignore >nul || echo dados/>> .gitignore
findstr /x /c:"__pycache__/" .gitignore >nul || echo __pycache__/>> .gitignore

rem primeira vez nesta pasta: liga ao repositorio
if not exist ".git" (
  git init -b main
  git remote add origin %REPO%
)

git add .
git rm -r --cached --ignore-unmatch dados __pycache__ >nul 2>nul

echo Arquivos que mudaram:
git status --short
git diff --cached --quiet
if not errorlevel 1 (
  echo   nenhum. Ja esta tudo no GitHub.
  echo.
  pause
  exit /b
)
echo.

set "MSG="
set /p "MSG=Descreva a mudanca (ou so aperte Enter): "
if "%MSG%"=="" set "MSG=Atualizacao %date% %time:~0,5%"

git commit -q -m "%MSG%"
echo.
echo Enviando...
git push -u origin main
if errorlevel 1 (
  echo.
  echo O envio falhou. Copie a mensagem acima e mande para o Claude.
) else (
  echo.
  echo Pronto! Enviado para %REPO%
)
echo.
pause
