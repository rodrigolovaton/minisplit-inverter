; Instalador del Simulador Mini Split Inverter - Escuela de Refrigeración del Perú
; Se compila con Inno Setup 6 (lo hace GitHub Actions; a mano: crear_instalador.bat).
; Requiere antes el ejecutable en carpeta:  dist\Simulador_MiniSplit_ERP\
;
; Se instala SIN permisos de administrador, en la carpeta del usuario
; (%LOCALAPPDATA%\Programs\Simulador MiniSplit ERP), así las actualizaciones funcionan
; en PCs de aula con cuentas restringidas.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "Simulador Mini Split Inverter ERP"
#define AppExe "Simulador_MiniSplit_ERP"

[Setup]
; AppId fijo: identifica al programa para actualizar encima (no cambiarlo nunca).
AppId={{E5D8A9CE-6CEF-4001-8A12-7B543F007B49}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName}
AppPublisher=Escuela de Refrigeración del Perú
DefaultDirName={autopf}\Simulador MiniSplit ERP
DefaultGroupName=Escuela de Refrigeración del Perú
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=Instalar_Simulador_MiniSplit_ERP
SetupIconFile=logo_erp.ico
UninstallDisplayIcon={app}\{#AppExe}.exe
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
; Al actualizar, se borran los archivos viejos del programa para no mezclar versiones.
Source: "dist\{#AppExe}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}.exe"
Name: "{group}\Desinstalar el simulador"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}.exe"; Tasks: escritorio

[Run]
; También se ejecuta en modo silencioso: así el simulador se vuelve a abrir después de actualizarse.
Filename: "{app}\{#AppExe}.exe"; Description: "Abrir el simulador"; Flags: nowait postinstall
