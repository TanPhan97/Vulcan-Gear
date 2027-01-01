; Vulcan Gear installer (Inno Setup 6). Built by packaging\build_exe.ps1, do not call it directly.
; Input: dist\VulcanGear\ (PyInstaller onedir). Output: dist\VulcanGear-Setup-<version>.exe
; - For this account only (no admin rights) or for all users (admin).
; - Uninstalling does NOT delete the user's projects or settings.
; - Update: run the installer of the new version over the old one (same AppId).

#ifndef AppVersion
  #define AppVersion "0.9.1"
#endif
#define AppName "Vulcan Gear"
#define AppExe "VulcanGear.exe"
; also in addin/VulcanGearAddin.cs and addin.py; "{{" is how Inno writes one brace
#define AddinId "{{7C1B5B0E-3B7C-4B52-9C40-5A2E6C1D8F63}"
#define AddinClass "Software\Classes\CLSID\{{7C1B5B0E-3B7C-4B52-9C40-5A2E6C1D8F63}"
#define ProgId "VulcanGear.Project"

[Setup]
AppId={{60A055CA-872F-4147-AE4A-5721D56B0C51}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Vulcan Augmetics
AppCopyright=Vulcan Augmetics
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=VulcanGear-Setup-{#AppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/ultra64
SolidCompression=yes
CloseApplications=yes
; SOLIDWORKS has the add-in open: an update must never close it
CloseApplicationsFilterExcludes=VulcanGearAddin.dll
UsedUserAreasWarning=no
ChangesAssociations=yes
ShowLanguageDialog=yes
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup

[Languages]
Name: "vi"; MessagesFile: "compiler:Default.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

; Inno Setup has no official Vietnamese translation: the messages users usually see.
[Messages]
vi.SetupAppTitle=Cài đặt
vi.SetupWindowTitle=Cài đặt - %1
vi.UninstallAppTitle=Gỡ cài đặt
vi.UninstallAppFullTitle=Gỡ cài đặt %1
vi.SelectLanguageTitle=Chọn ngôn ngữ cài đặt
vi.SelectLanguageLabel=Chọn ngôn ngữ dùng trong quá trình cài đặt.
vi.PrivilegesRequiredOverrideTitle=Chọn chế độ cài đặt
vi.PrivilegesRequiredOverrideInstruction=Cài đặt cho ai?
vi.PrivilegesRequiredOverrideText1=%1 có thể cài cho mọi người dùng (cần quyền quản trị) hoặc chỉ cho bạn.
vi.PrivilegesRequiredOverrideText2=%1 có thể cài chỉ cho bạn, hoặc cho mọi người dùng (cần quyền quản trị).
vi.PrivilegesRequiredOverrideAllUsers=Cài cho &mọi người dùng
vi.PrivilegesRequiredOverrideAllUsersRecommended=Cài cho &mọi người dùng (khuyên dùng)
vi.PrivilegesRequiredOverrideCurrentUser=Chỉ cài cho &tôi
vi.PrivilegesRequiredOverrideCurrentUserRecommended=Chỉ cài cho &tôi (khuyên dùng)
vi.ButtonBack=< &Quay lại
vi.ButtonNext=&Tiếp >
vi.ButtonInstall=&Cài đặt
vi.ButtonOK=OK
vi.ButtonCancel=Huỷ
vi.ButtonYes=&Có
vi.ButtonYesToAll=Có với &tất cả
vi.ButtonNo=&Không
vi.ButtonNoToAll=K&hông với tất cả
vi.ButtonFinish=&Hoàn tất
vi.ButtonBrowse=&Chọn...
vi.ButtonWizardBrowse=C&họn...
vi.ButtonNewFolder=&Tạo thư mục
vi.ExitSetupTitle=Thoát cài đặt
vi.ExitSetupMessage=Cài đặt chưa xong. Nếu thoát bây giờ, phần mềm sẽ không được cài.%n%nBạn có thể chạy lại trình cài đặt sau.%n%nThoát cài đặt?
vi.WelcomeLabel1=Chào mừng đến với trình cài đặt [name]
vi.WelcomeLabel2=Trình cài đặt sẽ cài [name/ver] lên máy tính của bạn.%n%nNên đóng các ứng dụng khác trước khi tiếp tục.
vi.WizardSelectDir=Chọn thư mục cài đặt
vi.SelectDirDesc=Cài [name] vào đâu?
vi.SelectDirLabel3=[name] sẽ được cài vào thư mục sau.
vi.SelectDirBrowseLabel=Bấm Tiếp để tiếp tục. Muốn chọn thư mục khác, bấm Chọn.
vi.DiskSpaceMBLabel=Cần ít nhất [mb] MB dung lượng trống.
vi.DirExistsTitle=Thư mục đã tồn tại
vi.DirExists=Thư mục:%n%n%1%n%nđã tồn tại. Vẫn cài vào thư mục này?
vi.WizardSelectTasks=Chọn tác vụ bổ sung
vi.SelectTasksDesc=Cần làm thêm những gì?
vi.SelectTasksLabel2=Chọn các tác vụ bổ sung khi cài [name], rồi bấm Tiếp.
vi.WizardReady=Sẵn sàng cài đặt
vi.ReadyLabel1=Trình cài đặt đã sẵn sàng cài [name] lên máy tính.
vi.ReadyLabel2a=Bấm Cài đặt để tiếp tục, hoặc Quay lại để xem/đổi lựa chọn.
vi.ReadyLabel2b=Bấm Cài đặt để tiếp tục.
vi.ReadyMemoDir=Thư mục cài đặt:
vi.ReadyMemoTasks=Tác vụ bổ sung:
vi.WizardPreparing=Đang chuẩn bị cài đặt
vi.PreparingDesc=Đang chuẩn bị cài [name] lên máy tính.
vi.ApplicationsFound=Các ứng dụng sau đang dùng file cần cập nhật. Nên để trình cài đặt tự đóng chúng.
vi.ApplicationsFound2=Các ứng dụng sau đang dùng file cần cập nhật. Nên để trình cài đặt tự đóng chúng. Sau khi cài xong, trình cài đặt sẽ mở lại chúng.
vi.CloseApplications=&Tự đóng các ứng dụng
vi.DontCloseApplications=&Không đóng
vi.SetupAppRunningError=[name] đang chạy.%n%nHãy đóng phần mềm rồi bấm OK để tiếp tục, hoặc Huỷ để thoát.
vi.UninstallAppRunningError=[name] đang chạy.%n%nHãy đóng phần mềm rồi bấm OK để tiếp tục, hoặc Huỷ để thoát.
vi.WizardInstalling=Đang cài đặt
vi.InstallingLabel=Vui lòng chờ trong khi [name] được cài lên máy tính.
vi.StatusExtractFiles=Đang giải nén file...
vi.StatusCreateIcons=Đang tạo lối tắt...
vi.StatusCreateRegistryEntries=Đang ghi registry...
vi.StatusSavingUninstall=Đang lưu thông tin gỡ cài đặt...
vi.StatusRunProgram=Đang hoàn tất cài đặt...
vi.StatusRollback=Đang hoàn tác thay đổi...
vi.FinishedHeadingLabel=Đã cài xong [name]
vi.FinishedLabelNoIcons=[name] đã được cài lên máy tính.
vi.FinishedLabel=[name] đã được cài lên máy tính. Mở phần mềm bằng lối tắt đã tạo.
vi.ClickFinish=Bấm Hoàn tất để đóng trình cài đặt.
vi.RunEntryExec=Mở %1
vi.ConfirmUninstall=Gỡ hoàn toàn %1 khỏi máy tính?%n%n(Dự án và cài đặt của bạn vẫn được giữ lại.)
vi.UninstallStatusLabel=Vui lòng chờ trong khi %1 được gỡ khỏi máy tính.
vi.UninstalledAll=Đã gỡ %1 khỏi máy tính.
vi.UninstalledMost=Đã gỡ xong %1.%n%nMột số mục không xoá được, bạn có thể xoá thủ công.
vi.WizardUninstalling=Trạng thái gỡ cài đặt
vi.StatusUninstalling=Đang gỡ %1...
vi.AdminPrivilegesRequired=Cần đăng nhập bằng tài khoản quản trị để cài đặt chế độ này.
vi.WindowsVersionNotSupported=Phần mềm cần Windows 10 trở lên.

[CustomMessages]
vi.AdditionalIcons=Tuỳ chọn bổ sung:
en.AdditionalIcons=Additional options:
vi.LaunchProgram=Mở %1 ngay
vi.DesktopIcon=Tạo lối tắt trên màn hình &Desktop
en.DesktopIcon=Create a &desktop shortcut
vi.AssocVgear=&Mở file .vgear bằng Vulcan Gear
en.AssocVgear=&Open .vgear files with Vulcan Gear
vi.FileTypeName=Dự án Vulcan Gear
en.FileTypeName=Vulcan Gear Project
vi.NoWebView2=Không tìm thấy Microsoft Edge WebView2 Runtime (Windows 10/11 thường có sẵn).%n%nVulcan Gear cần WebView2 để hiển thị giao diện. Sau khi cài xong, nếu phần mềm không mở được, hãy tải WebView2 Runtime tại:%nhttps://developer.microsoft.com/microsoft-edge/webview2/%n%nTiếp tục cài đặt?
en.NoWebView2=Microsoft Edge WebView2 Runtime was not found (it usually ships with Windows 10/11).%n%nVulcan Gear needs WebView2 to show its interface. If the app does not start after installing, download the WebView2 Runtime from:%nhttps://developer.microsoft.com/microsoft-edge/webview2/%n%nContinue installing?
vi.UninstallProgram=Gỡ cài đặt %1
en.UninstallProgram=Uninstall %1

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assocvgear"; Description: "{cm:AssocVgear}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\VulcanGear\*"; DestDir: "{app}"; Excludes: "VulcanGearAddin.dll"; Flags: ignoreversion recursesubdirs createallsubdirs
; without ignoreversion: the same version is not written again, it may be open in SOLIDWORKS
Source: "..\dist\VulcanGear\_internal\addin\VulcanGearAddin.dll"; DestDir: "{app}\_internal\addin"; Flags: skipifsourcedoesntexist uninsrestartdelete

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; HKA = HKCU when installed for this account, HKLM when for all users
Root: HKA; Subkey: "Software\Classes\.vgear"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: assocvgear
Root: HKA; Subkey: "Software\Classes\.vgear\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: assocvgear
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "{cm:FileTypeName}"; Flags: uninsdeletekey; Tasks: assocvgear
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"; Tasks: assocvgear
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: assocvgear
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".vgear"; ValueData: ""; Flags: uninsdeletekey
; Task Pane add-in: SOLIDWORKS only reads HKLM, so this needs an installation for all users (see addin.py)
Root: HKLM; Subkey: "{#AddinClass}"; ValueType: string; ValueName: ""; ValueData: "VulcanGear.Addin"; Flags: uninsdeletekey; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\ProgId"; ValueType: string; ValueName: ""; ValueData: "VulcanGear.Addin"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "mscoree.dll"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Both"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: "Class"; ValueData: "VulcanGear.Addin"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: "Assembly"; ValueData: "VulcanGearAddin, Version=1.0.0.0, Culture=neutral, PublicKeyToken=null"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: "RuntimeVersion"; ValueData: "v4.0.30319"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "{#AddinClass}\InprocServer32"; ValueType: string; ValueName: "CodeBase"; ValueData: "{code:AddinUrl}"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\Classes\VulcanGear.Addin"; ValueType: string; ValueName: ""; ValueData: "VulcanGear.Addin"; Flags: uninsdeletekey; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\Classes\VulcanGear.Addin\CLSID"; ValueType: string; ValueName: ""; ValueData: "{#AddinId}"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\SolidWorks\AddIns\{#AddinId}"; ValueType: dword; ValueName: ""; ValueData: "1"; Flags: uninsdeletekey; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\SolidWorks\AddIns\{#AddinId}"; ValueType: string; ValueName: "Title"; ValueData: "Vulcan Gear"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\SolidWorks\AddIns\{#AddinId}"; ValueType: string; ValueName: "Description"; ValueData: "Gears from Vulcan Gear"; Check: IsAdminInstallMode
Root: HKLM; Subkey: "Software\Vulcan Augmetics\Vulcan Gear"; ValueType: string; ValueName: "Command"; ValueData: """{app}\{#AppExe}"""; Flags: uninsdeletekey; Check: IsAdminInstallMode
; what the app has written itself when the panel was switched on
Root: HKCU; Subkey: "{#AddinClass}"; Flags: dontcreatekey uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\VulcanGear.Addin"; Flags: dontcreatekey uninsdeletekey
Root: HKCU; Subkey: "Software\SolidWorks\AddInsStartup\{#AddinId}"; Flags: dontcreatekey uninsdeletekey
Root: HKCU; Subkey: "Software\Vulcan Augmetics\Vulcan Gear"; Flags: dontcreatekey uninsdeletekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
function HasWebView2(): Boolean;
var
  V, Key: String;
begin
  Key := 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\' + Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\' + Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\' + Key, 'pv', V) and (V <> '') and (V <> '0.0.0.0'));
end;

function AddinUrl(Param: String): String;
begin
  Result := ExpandConstant('{app}\_internal\addin\VulcanGearAddin.dll');
  StringChangeEx(Result, '\', '/', True);
  Result := 'file:///' + Result;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not HasWebView2() then
    Result := SuppressibleMsgBox(CustomMessage('NoWebView2'), mbConfirmation, MB_YESNO, IDYES) = IDYES;
end;
