@rem NOVA AI Gradle wrapper (Windows)
@if "%DEBUG%"=="" @echo off
@rem Set local scope for the variables with windows NT shell
if "%OS%"=="Windows_NT" setlocal

set DIRNAME=%~dp0
if "%DIRNAME%"=="" set DIRNAME=.
set APP_BASE_NAME=%~n0
set APP_HOME=%DIRNAME%

set DEFAULT_JVM_OPTS=

set GRADLE_VERSION=8.0

if not defined JAVA_HOME goto findJavaFromJavaHome
set JAVA_EXE=%JAVA_HOME%\bin\java.exe
if exist "%JAVA_EXE%" goto init

:findJavaFromJavaHome
set JAVA_EXE=java.exe
where %JAVA_EXE% 2>nul >nul
if errorlevel 1 goto init
goto init

:init
rem Get command line arguments, handle Windows variants

if not "%OS%"=="Windows_NT" goto win9xME_args
if "%@eval[2+2]"=="4" goto 4NT_args

:win9xME_args
rem Slurp the command line arguments.
set CMD_LINE_ARGS=
set _SKIP=2

:win9xME_args_slurp
if "x%~1"=="x" goto execute

set CMD_LINE_ARGS=%*
goto execute

:4NT_args
rem Get arguments from the 4NT Shell from JP Software
set CMD_LINE_ARGS=%$

:execute
rem Setup the command line

set CLASSPATH=%APP_HOME%\gradle\wrapper\gradle-wrapper.jar

rem Execute Gradle
"%JAVA_EXE%" %DEFAULT_JVM_OPTS% -classpath "%CLASSPATH%" org.gradle.wrapper.GradleWrapperMain %CMD_LINE_ARGS%

:end
rem End scope for windows NT.
if "%OS%"=="Windows_NT" endlocal
