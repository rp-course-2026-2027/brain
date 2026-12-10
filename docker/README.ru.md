# Руководство по контейнерам

[English](README.md) | [Русский](README.ru.md)

Ubuntu 26.04 и ROS 2 Lyrical Luth. Все команды ниже выполняются из корня
репозитория и требуют Docker с BuildKit. Сборка и тестирование образов пока не
проводились. Основная версия документации — английская.

## Выбор зависимостей

Образы зависимостей не зависят от исходников приложения. Собирайте только те
стадии, которые нужны конкретному сервису:

| Стадия | Содержимое поверх Ubuntu |
| --- | --- |
| `core` | ROS base и Fast DDS RMW |
| `control` | Core + ros2_control и ros2_controllers |
| `nav2` | Core + Nav2 и пакет запуска |
| `moveit` | Core + MoveIt |
| `full` | Core + control, Nav2 и MoveIt |

Каждый вариант наследуется от `core`. Выбранные apt-пакеты устанавливаются вместе
с транзитивными зависимостями, которые могут пересекаться между вариантами.
`core` явно не устанавливает тяжёлые робототехнические стеки. Это варианты
зависимостей, а не утверждённый список модулей приложения.

```bash
docker build -f docker/Dockerfile --target core -t brain/ros-core:lyrical .
docker build -f docker/Dockerfile --target control -t brain/ros-control:lyrical .
docker build -f docker/Dockerfile --target nav2 -t brain/ros-nav2:lyrical .
docker build -f docker/Dockerfile --target moveit -t brain/ros-moveit:lyrical .
docker build -f docker/Dockerfile --target full -t brain/ros-full:lyrical .
```

Запускайте только нужные команды. BuildKit пропускает несвязанные стадии.
Общие слои переиспользуются; изменение исходников сервиса не сбрасывает кеш
слоёв с зависимостями.

## Сборка приложения

`DEPENDENCY_IMAGE` выбирает локальную стадию или заранее собранный образ
зависимостей. По умолчанию используется `core`. Компиляция и runtime используют
одну и ту же выбранную базу.

```bash
# Сборка зависимостей в рамках текущей сборки.
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE=nav2 -t brain/navigation:dev .

# Использование образа MoveIt, собранного ранее.
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE=brain/ros-moveit:lyrical \
  -t brain/manipulation:dev .

# Среда разработки со всеми робототехническими зависимостями.
docker build -f docker/Dockerfile --target dev \
  --build-arg DEPENDENCY_IMAGE=full -t brain:dev .
```

Стадия `build` добавляет компиляторы, colcon, CMake, Ninja и ccache, устанавливает
зависимости workspace через rosdep и компилирует пакеты, найденные в `workspace/`.
Стадия `dev` дополнительно предоставляет uv и Ruff. Стадия `runtime` наследуется
от выбранного образа зависимостей и копирует `/workspace/install` из `build`,
не наследуя компиляторы и исходники. Статическая линковка не навязывается.

Сейчас workspace содержит только `.gitkeep`; установка зависимостей пакетов и
компиляция пропускаются. Структура каталогов и границы сервисов ещё обсуждаются.
Общий скрипт собирает все найденные пакеты workspace: выбор отдельных пакетов
приложения для каждого сервиса пока не реализован.

Runtime должен содержать все зависимости, необходимые приложению при выполнении.
Пакеты, установленные rosdep только в `build`, не переносятся при копировании
каталога install. Когда появятся модули, добавьте их runtime-зависимости в нужный
базовый образ. Версии Ubuntu, ROS и архитектура CPU должны совпадать у сборки
и runtime.

## Переиспользование и комбинации образов

Образы зависимостей можно использовать в отдельных Dockerfile сервисов:

```dockerfile
FROM brain/ros-moveit:lyrical AS runtime
COPY --from=application-build --chown=brain:brain /workspace/install/ /workspace/install/
```

Здесь `application-build` — ранее объявленная стадия компиляции или существующий
образ с собранным приложением. Копируются артефакты приложения; библиотеки ROS,
плагины и ресурсы остаются доступными через родительский образ.

Для своей комбинации создайте небольшой Dockerfile зависимостей:

```dockerfile
FROM brain/ros-core:lyrical
USER root
RUN install-dependencies features nav2 moveit
USER brain
```

Соберите его с тегом и передайте этот тег в `DEPENDENCY_IMAGE`. Две инструкции
`FROM` не объединяют образы. Для использования на других машинах или в CI
опубликуйте образы в реестре и указывайте полные ссылки на них. Локальный образ
должен быть доступен выбранному сборщику. Для совместных сборок предпочтительны
ссылки по digest: теги могут быть переназначены. Автоматической публикации нет.

## Выбор версий зависимостей

Версии задаются через `--build-arg ИМЯ=ЗНАЧЕНИЕ`. Дистрибутив ROS остаётся
**Lyrical**, поддерживаемая ОС — **Ubuntu 26.04 (Resolute)**. Эти параметры не
обеспечивают автоматическую совместимость с другими выпусками ROS или Ubuntu.

| Параметр | По умолчанию | Что выбирает |
| --- | --- | --- |
| `UBUNTU_IMAGE` | `ubuntu:26.04` | Базовый образ Ubuntu; можно указать digest образа Ubuntu 26.04 |
| `DEPENDENCY_IMAGE` | `core` | Стадию зависимостей или готовый образ, в том числе по digest |
| `ROS_APT_SOURCE_VERSION` | `1.3.0` | Версию пакета настройки apt-репозитория ROS, а не версию дистрибутива ROS |
| `ROS_BASE_VERSION` | не задан | Точную Debian-версию `ros-lyrical-ros-base` |
| `RMW_FASTRTPS_VERSION` | не задан | Точную Debian-версию `ros-lyrical-rmw-fastrtps-cpp` |
| `ROS2_CONTROL_VERSION` | не задан | Точную Debian-версию `ros-lyrical-ros2-control` |
| `ROS2_CONTROLLERS_VERSION` | не задан | Точную Debian-версию `ros-lyrical-ros2-controllers` |
| `NAV2_VERSION` | не задан | Точную Debian-версию `ros-lyrical-navigation2` |
| `NAV2_BRINGUP_VERSION` | не задан | Точную Debian-версию `ros-lyrical-nav2-bringup` |
| `MOVEIT_VERSION` | не задан | Точную Debian-версию `ros-lyrical-moveit` |
| `UV_VERSION` | `0.9.16` | Версию uv на стадии `dev` |
| `RUFF_VERSION` | `0.14.8` | Версию Ruff на стадии `dev` |

Если версия ROS-пакета не задана или пуста, apt выбирает версию-кандидат из
репозитория. Заданная версия передаётся как `пакет=версия`; недоступная или
несовместимая версия приводит к ошибке установки. Указывайте полную Debian-версию,
включая epoch, суффикс выпуска и метку времени сборки, если они присутствуют,
а не только версию исходного проекта. Доступные версии можно посмотреть в ранее
собранном core-образе; команда скачает индексы apt, но не сами стеки:

См. документацию APT: [установка точной версии](https://manpages.debian.org/bookworm/apt/apt-get.8.en.html)
и [просмотр доступных версий](https://manpages.debian.org/bookworm/apt/apt-cache.8.en.html).

```bash
docker run --rm --user root brain/ros-core:lyrical bash -c \
  'apt-get update && apt-cache madison ros-lyrical-moveit ros-lyrical-navigation2 ros-lyrical-ros2-control'

# Замените заглушку точной версией из вывода apt-cache.
MOVEIT_DEB_VERSION='<exact Debian version>'
docker build -f docker/Dockerfile --target moveit \
  --build-arg MOVEIT_VERSION="$MOVEIT_DEB_VERSION" \
  -t brain/ros-moveit:pinned .

docker build -f docker/Dockerfile --target dev \
  --build-arg DEPENDENCY_IMAGE=brain/ros-moveit:pinned \
  --build-arg UV_VERSION=0.9.16 --build-arg RUFF_VERSION=0.14.8 \
  -t brain:dev .
```

Параметры версий действуют только на стадиях, которые устанавливают эти пакеты.
Если `DEPENDENCY_IMAGE` ссылается на внешний образ, его содержимое ROS/Ubuntu уже
собрано: для изменения версий нужно пересобрать этот образ зависимостей.
В собственном Dockerfile зависимостей объявите соответствующие `ARG` перед
`RUN install-dependencies features`. Скрипт читает одноимённые переменные окружения.

Фиксация метапакета **не фиксирует** все его транзитивные зависимости. Компиляторы,
системные пакеты и зависимости, разрешаемые rosdep, также следуют apt, если
не ограничены отдельно. Для повторного использования неизменного набора
опубликуйте образ зависимостей и выбирайте его по digest. Замените заглушку
реальным digest из реестра:

```bash
docker build -f docker/Dockerfile --target runtime \
  --build-arg DEPENDENCY_IMAGE='ghcr.io/your-org/ros-moveit@sha256:<digest>' \
  -t brain/manipulation:dev .
```

Это фиксирует содержимое образа зависимостей, но не последующие установки
apt/rosdep на стадии сборки. Для воспроизводимой пересборки всего стека нужно
зафиксировать полный граф зависимостей и сохранять пакеты в репозитории со
снимками. Старые версии могут исчезать из обычных apt-репозиториев.
`UBUNTU_IMAGE` принимает `ubuntu:26.04@sha256:<digest>` для фиксации образа ОС.

## Скрипты и разработка

- `scripts/install-dependencies.sh`: устанавливает `base`, выбранные `features`,
  `build`, `dev` или найденные зависимости `workspace`. Выполняется от root внутри
  образа; features требуют base, а dev/workspace — инструментов build.
- `scripts/build.sh`: собирает найденные пакеты с Ninja и ccache в общий каталог
  install без символических ссылок на исходники.
- `scripts/entrypoint.sh`: подключает ROS и, при наличии, окружение приложения,
  затем запускает команду контейнера.
- `scripts/healthcheck.sh`: проверяет инициализацию middleware, а не готовность робота.

```bash
docker run --rm -it --init \
  --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$(pwd)/workspace,dst=/workspace" \
  brain:dev bash

# Внутри контейнера разработки:
build-workspace
uv --version
ruff check .
```

Образы dev и runtime по умолчанию используют непривилегированного пользователя.
Bind mount сохраняет исходники и результаты сборки на хосте; совпадение UID/GID
предотвращает появление файлов с владельцем root на Linux. В dev HOME находится
в `/tmp/brain-home`, кеш ccache — в `/workspace/.ccache`. Команда по умолчанию —
`sleep infinity`; робот автоматически не запускается.

Контекст сборки — корень репозитория. `Dockerfile.dockerignore` ограничивает его
содержимое и исключает результаты сборки workspace. Compose содержит только имя
проекта и пустые services; корневая `.devcontainer/` и CI остаются заготовками.
Доступ к устройствам, sim/real bring-up, восстановление приложения и изоляция
DDS/Zenoh не настроены до появления требований приложения.

По умолчанию версии ROS apt-source, uv и Ruff зафиксированы; Ubuntu и ROS-пакеты
следуют репозиториям. Способы явной фиксации и ограничения описаны в разделе
выбора версий выше.

## Источники

Исследование проведено 2026-12-10:

- [Анонс выпуска Lyrical](https://discourse.openrobotics.org/t/ros-2-lyrical-luth-released/55021)
- [Выпущенные пакеты ROS и платформы](https://github.com/ros/rosdistro/blob/master/lyrical/distribution.yaml)
- [Официальный пакет ROS apt-source](https://github.com/ros-infrastructure/ros-apt-source/releases/tag/1.3.0)
- [Стадии Docker и внешние образы](https://docs.docker.com/build/building/multi-stage/)
- [Ignore-файлы для отдельных Dockerfile](https://docs.docker.com/build/concepts/context/#dockerignore-files)
- [Аргументы сборки Docker](https://docs.docker.com/build/building/variables/)
