; The setup program. One click: it copies the app, fetches the speech models from their makers, and puts a picture on the desktop.
; For this Windows user only, so no administrator password. Built by build.ps1 with Inno Setup 6.7.
#include "build\facts.iss"

[Setup]
AppId={{6E0B5C0C-2B0E-4C39-9B7B-52B1B6C6D5A7}
AppName=رونویس
AppVersion={#AppVersion}
AppVerName=رونویس {#AppVersion}
AppPublisher=Roonevis
AppPublisherURL=https://github.com/n9e6y/roonevis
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
ShowLanguageDialog=no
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

[Messages]
SetupWindowTitle=نصب %1
WizardReady=نصب رونویس
ReadyLabel1=«نصب» را بزنید. بقیهٔ کارها خودش انجام می‌شود.
ReadyLabel2b=فایل زبان فارسی هم همین حالا از اینترنت دانلود می‌شود (حدود ۱۷۴ مگابایت). فقط یک بار لازم است و بعد برنامه بدون اینترنت کار می‌کند.
FinishedHeadingLabel=رونویس آماده است
FinishedLabel=از این به بعد با آیکون «رونویس» روی دسکتاپ بازش کنید.
ClickFinish=
ConfirmUninstall=%1 از این کامپیوتر برداشته شود؟ متن‌ها و فایل‌های صوتی شما سر جایشان می‌مانند.

[InstallDelete]
; Libraries of an older version must not mix with the new ones
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Roonevis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
#include "build\files.iss"

[Icons]
Name: "{autodesktop}\رونویس"; Filename: "{app}\Roonevis.exe"
Name: "{autoprograms}\رونویس"; Filename: "{app}\Roonevis.exe"

[Run]
Filename: "{tmp}\webview2.exe"; Parameters: "/silent /install"; StatusMsg: "آماده کردن پنجرهٔ برنامه…"; Check: FileExists(ExpandConstant('{tmp}\webview2.exe'))
Filename: "{app}\Roonevis.exe"; Description: "باز کردن رونویس"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Only what can be downloaded again. Her list, corrections and settings stay, in case she installs it again.
Type: filesandordirs; Name: "{localappdata}\Roonevis\models"

[Code]
var
  Page: TDownloadWizardPage;
  Wanted: Integer;

procedure InitializeWizard;
begin
  Page := CreateDownloadPage('دانلود فایل زبان فارسی', 'تا پایان دانلود، اینترنت را وصل نگه دارید.', nil);
  Page.ShowBaseNameInsteadOfUrl := True;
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
    Labels[0] := 'امتحان دوباره';
    if HasWebView then begin
      Labels[1] := 'ادامه بدون آن';
      Explained := 'اینترنت را بررسی کنید و دوباره امتحان کنید. اگر بدون آن ادامه دهید، برنامه نصب می‌شود و بعداً همین فایل را داخل خودش دانلود می‌کند.';
    end else begin
      Labels[1] := 'برگشت';
      Explained := 'اینترنت را بررسی کنید و دوباره امتحان کنید. هنوز چیزی نصب نشده است.';
    end;
    if SuppressibleTaskDialogMsgBox('دانلود کامل نشد', Explained, mbError, MB_YESNO, Labels, 0, IDNO) <> IDYES then begin
      Result := HasWebView;
      Exit;
    end;
  until False;
end;

function NextButtonClick(PageNow: Integer): Boolean;
begin
  Result := (PageNow <> wpReady) or Download;
end;
