; The setup program. It asks for the language and then needs one click: it copies the app, fetches the speech models from
; their makers, and puts a picture on the desktop. The app updates itself with it too, without a question (/SILENT /UPDATE=1).
; For this Windows user only, so no administrator password. Built by build.ps1 with Inno Setup 6.7.
#include "build\facts.iss"

[Setup]
AppId={{6E0B5C0C-2B0E-4C39-9B7B-52B1B6C6D5A7}
AppName={cm:Title}
AppVersion={#AppVersion}
AppVerName={cm:Title} {#AppVersion}
AppPublisher={#Author}
AppPublisherURL={#AuthorLink}
AppUpdatesURL={#ProjectLink}/releases/latest
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Roonevis Setup
DefaultDirName={localappdata}\Programs\Roonevis
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
; Asks every time. Persian is selected first whatever the language of Windows is, and in an update the one from last time.
ShowLanguageDialog=yes
LanguageDetectionMethod=none
ExtraDiskSpaceRequired={#ModelBytes}
SetupIconFile=roonevis.ico
WizardSmallImageFile=logo.bmp
UninstallDisplayIcon={app}\Roonevis.exe
WizardStyle=modern
SolidCompression=yes
Compression=lzma2/max
OutputDir=..\dist
OutputBaseFilename=Roonevis-Setup

[Languages]
Name: "fa"; MessagesFile: "compiler:Default.isl,Farsi.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
; The question itself, before anyone has chosen
SelectLanguageTitle=رونویس | Roonevis
SelectLanguageLabel=زبان را انتخاب کنید.%nChoose your language.

fa.SetupWindowTitle=نصب %1
fa.WizardReady=نصب رونویس
fa.ReadyLabel1=«نصب» را بزنید. بقیهٔ کارها خودش انجام می‌شود.
fa.ReadyLabel2b=فایل زبان فارسی هم همین حالا از اینترنت دانلود می‌شود (حدود ۱۷۴ مگابایت). فقط یک بار لازم است و بعد برنامه بدون اینترنت کار می‌کند.
fa.FinishedHeadingLabel=رونویس آماده است
fa.FinishedLabel=از این به بعد با آیکون «رونویس» روی دسکتاپ بازش کنید.
fa.ConfirmUninstall=%1 از این کامپیوتر برداشته شود؟ متن‌ها و فایل‌های صوتی شما سر جایشان می‌مانند.

en.SetupWindowTitle=Install %1
en.WizardReady=Install Roonevis
en.ReadyLabel1=Press “Install”. Everything else happens by itself.
en.ReadyLabel2b=The Persian language file is downloaded now too (about 174 MB). This is needed only once. After that the app works without internet.
en.FinishedHeadingLabel=Roonevis is ready
en.FinishedLabel=From now on, open it with the “Roonevis” icon on the desktop.
en.ConfirmUninstall=Remove %1 from this computer? Your texts and recordings stay where they are.

ClickFinish=

[CustomMessages]
fa.Title=رونویس
en.Title=Roonevis
; The name of the icon in the other language, so that changing the language doesn't leave two of them
fa.OtherTitle=Roonevis
en.OtherTitle=رونویس
fa.Preparing=آماده کردن پنجرهٔ برنامه…
en.Preparing=Preparing the window of the app…
fa.Open=باز کردن رونویس
en.Open=Open Roonevis
fa.DownloadTitle=دانلود فایل زبان فارسی
en.DownloadTitle=Downloading the Persian language file
fa.DownloadNote=تا پایان دانلود، اینترنت را وصل نگه دارید.
en.DownloadNote=Please stay connected to the internet until it is done.
fa.NotComplete=دانلود کامل نشد
en.NotComplete=The download is not complete
fa.Again=امتحان دوباره
en.Again=Try again
fa.Without=ادامه بدون آن
en.Without=Continue without it
fa.WithoutNote=اینترنت را بررسی کنید و دوباره امتحان کنید. اگر بدون آن ادامه دهید، برنامه نصب می‌شود و بعداً همین فایل را داخل خودش دانلود می‌کند.
en.WithoutNote=Check the internet and try again. If you continue without it, the app is installed and downloads this file later, inside the app.
fa.Back=برگشت
en.Back=Back
fa.BackNote=اینترنت را بررسی کنید و دوباره امتحان کنید. هنوز چیزی نصب نشده است.
en.BackNote=Check the internet and try again. Nothing is installed yet.

[InstallDelete]
; Libraries of an older version must not mix with the new ones
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{autodesktop}\{cm:OtherTitle}.lnk"
Type: files; Name: "{autoprograms}\{cm:OtherTitle}.lnk"

[Files]
Source: "..\dist\Roonevis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
#include "build\files.iss"

[Icons]
Name: "{autodesktop}\{cm:Title}"; Filename: "{app}\Roonevis.exe"
Name: "{autoprograms}\{cm:Title}"; Filename: "{app}\Roonevis.exe"

[Run]
Filename: "{tmp}\webview2.exe"; Parameters: "/silent /install"; StatusMsg: "{cm:Preparing}"; Check: FileExists(ExpandConstant('{tmp}\webview2.exe'))
Filename: "{app}\Roonevis.exe"; Description: "{cm:Open}"; Flags: nowait postinstall skipifsilent
; After an update from inside the app, it comes back by itself
Filename: "{app}\Roonevis.exe"; Flags: nowait skipifnotsilent; Check: Updating

[UninstallDelete]
; Only what can be downloaded again. Her list, corrections and settings stay, in case she installs it again.
Type: filesandordirs; Name: "{localappdata}\Roonevis\models"
Type: filesandordirs; Name: "{localappdata}\Roonevis\updates"

[Code]
var
  Page: TDownloadWizardPage;
  Wanted: Integer;

procedure InitializeWizard;
begin
  Page := CreateDownloadPage(CustomMessage('DownloadTitle'), CustomMessage('DownloadNote'), nil);
  Page.ShowBaseNameInsteadOfUrl := True;
end;

{ Started by the app itself, for a new version (system.run_setup) }
function Updating: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

{ The menus of the app begin in this language, until she chooses one there }
procedure CurStepChanged(Step: TSetupStep);
begin
  if Step = ssPostInstall then begin
    ForceDirectories(ExpandConstant('{localappdata}\Roonevis'));
    SaveStringToFile(ExpandConstant('{localappdata}\Roonevis\language'), ActiveLanguage, False);
  end;
end;

procedure AddIfMissing(Folder, Name, Url, Checksum: String);
var
  There: String;
begin
  There := ExpandConstant(Folder) + '\' + Name;
  try
    if FileExists(There) and (GetSHA256OfFile(There) = Checksum) then Exit;
  except
    Log('Not readable, so download it again: ' + There);
  end;
  Page.Add(Url, Name, Checksum);
  Wanted := Wanted + 1;
end;

{ The part of Windows that shows our window. Windows 11 has it, and nearly every Windows 10. }
function HasWebView: Boolean;
var
  Version: String;
begin
  Result := (RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version)
    or RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version))
    and (Version <> '') and (Version <> '0.0.0.0');
end;

{ True when everything is here, or when she chooses to get the model later, inside the app. }
function Download: Boolean;
var
  Labels: TArrayOfString;
  Explained: String;
begin
  Result := False;
  repeat
    Page.Clear;
    Wanted := 0;
    if not HasWebView then begin
      Page.Add('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'webview2.exe', '');
      Wanted := Wanted + 1;
    end;
#include "build\downloads.iss"
    if Wanted = 0 then begin
      Result := True;
      Exit;
    end;
    Page.Show;
    try
      try
        Page.Download;
        Result := True;
      except
        Log('Download: ' + GetExceptionMessage);
      end;
    finally
      Page.Hide;
    end;
    if Result then Exit;
    SetArrayLength(Labels, 2);
    Labels[0] := CustomMessage('Again');
    if HasWebView then begin
      Labels[1] := CustomMessage('Without');
      Explained := CustomMessage('WithoutNote');
    end else begin
      Labels[1] := CustomMessage('Back');
      Explained := CustomMessage('BackNote');
    end;
    if SuppressibleTaskDialogMsgBox(CustomMessage('NotComplete'), Explained, mbError, MB_YESNO, Labels, 0, IDNO) <> IDYES then begin
      Result := HasWebView;
      Exit;
    end;
  until False;
end;

function NextButtonClick(PageNow: Integer): Boolean;
begin
  Result := (PageNow <> wpReady) or Download;
end;
