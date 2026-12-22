# Как выложить проект на GitHub

[English → GITHUB.en.md](GITHUB.en.md)

## Что подготовлено
В папке уже есть всё нужное: `.gitignore`, `LICENSE` (MIT), `requirements.txt`, `.github/workflows/tests.yml` (автотесты на GitHub), `README.md` (русский) и `README.en.md` (English).
В `LICENSE` уже указан автор ZadrotBot, менять ничего не нужно.

## Что НЕ попадёт на GitHub (так задумано)
- `icons/*.png` — значки вы вырезали из скриншотов игры, это материалы Digital Extremes. Они в `.gitignore`, останутся только у вас на компьютере.
- Ваши настройки, закрепления и кэш лежат в `C:\Users\ВАШ_ПОЛЬЗОВАТЕЛЬ\.wfcompanion`, это вне папки проекта, туда git не заглядывает.

## Способ 1. Без командной строки (проще всего)
1. Зарегистрируйтесь на https://github.com и нажмите **New repository**.
2. Имя, например, `wf-companion`. Видимость: **Private**, если не уверены (потом можно сделать Public в Settings). Галочки «Add README / .gitignore / license» **не ставьте**.
3. Нажмите **Create repository**, затем ссылку **uploading an existing file**.
4. Откройте папку проекта, выделите всё содержимое (включая скрытые `.gitignore` и `.github`) и перетащите в окно браузера. Папка `.github` через браузер иногда не загружается: тогда используйте способ 2 или GitHub Desktop.
5. Внизу нажмите **Commit changes**.

## Способ 2. GitHub Desktop (удобно, без команд)
1. Скачайте https://desktop.github.com и войдите в аккаунт.
2. **File → Add local repository…** → выберите папку проекта → предложит **create a repository**.
3. Нажмите **Commit to main**, затем **Publish repository** (снимите галочку Keep this code private, если хотите открытый).

## Способ 3. Git в командной строке
Установите Git: https://git-scm.com/download/win. Затем в папке проекта:
```
git init -b main
git add .
git status
git commit -m "WF Companion: first version"
git remote add origin https://github.com/ZadrotBot/wf-companion.git
git push -u origin main
```
Перед коммитом `git status` покажет, что именно уйдёт: в списке не должно быть `icons/*.png` и `__pycache__`.

## Обновления потом
- GitHub Desktop: изменили файлы → **Commit** → **Push origin**.
- Командная строка: `git add .` → `git commit -m "что изменили"` → `git push`.

## Релиз для скачивания (по желанию)
На странице репозитория: **Releases → Create a new release** → тег `v1.0` → приложите zip проекта. Тогда друзья скачают архив без git.

## Проверка автотестов
После первой загрузки откройте вкладку **Actions**: должен пройти зелёный запуск `tests`. Если красный, откройте его и пришлите мне текст ошибки.

## Релиз с установщиком (.exe)
Автосборка описана в `.github/workflows/release.yml`.
1. **Пробная сборка:** вкладка **Actions → release → Run workflow**. Через 5–10 минут в запуске появится архив `WF-Companion-Windows` (установщик и портативная версия). Скачайте, установите, проверьте.
2. **Настоящий релиз:** **Releases → Create a new release**, новый тег (например `v1.1.0`) → **Publish release**. Автосборка сама приложит `WF-Companion-Setup.exe` и `WF-Companion-portable.zip` к релизу (через 5–10 минут).
3. Если сборка красная, откройте её, раскройте красный шаг и пришлите текст ошибки.
