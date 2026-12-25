"""The sentences of the IDE that the helper has to recognise, by meaning.

This is the only place a display language is known. A window is told from
another by an element's identity wherever it has one (smcint/ide/dialogs.py);
the IDE's message boxes have none, all being one view with a different
sentence in it, so which question is being asked can only be read. A button
is never chosen by its caption.

Another language is another entry of `SENTENCES`. The Traditional Chinese
ones were measured on Sysmac Studio 1.54, 1.63 and 1.68 (SPEC 7). All nine
are the IDE's own strings, read from the language files 1.68 installs
(Languages/<culture>/*.xml) by their ids: NexBuild.Rebuild.Confirm,
Solution.ConfirmSave, ConfirmDeleteQuestion, SaveQuestion and
DataType.SelectError; the import's is PlcOpenXml.Completed of PlcOpenXml and
PlcOpenXml.Import.SimpleProcessName, then DetailedMessagesAreOnOutputWindow
on a line of its own, which is how the Traditional Chinese one reads.
The import of motor sizing tool results says its own, read from the
SizingToolImporter files 1.63 installs, each id after `SizingToolImporter.`:
ConfirmMessage, ImportErrorNotExistMessage and ImportErrorExistErrorMessage;
the refusals, in the order of `SIZING_REFUSALS`, ValidationErrorExist-,
FileAccess-, InvalidFileFormat-, UnknownErrorOccured-, NodeAddressDuplicate-,
DeviceNameDuplicate-, AxisNoDuplicate-, AxisNameDuplicate-,
AxisGroupNoDuplicate- and AxisGroupNameDuplicateErrorMessage; and
ProgressDialogMessage for `PROGRESS_SAYINGS`. The Traditional Chinese ones
were measured on 1.63 (SPEC 9.1 F81).
"""

import re

REBUILD_CONFIRMATION = "rebuild_confirmation"
SAVE_NOTICE = "save_notice"
IMPORT_DONE = "import_done"
DELETE_QUESTION = "delete_question"
SAVE_ON_EXIT = "save_on_exit"
SELECTION_WRONG = "selection_wrong"
SIZING_CONFIRMATION = "sizing_confirmation"
SIZING_DONE = "sizing_done"
SIZING_DONE_SKIPPING = "sizing_done_skipping"
# A file the import of motor sizing tool results refused whole.
SIZING_REFUSALS = ("sizing_controller_errors", "sizing_unreadable",
                   "sizing_invalid", "sizing_system_error",
                   "sizing_addresses_twice", "sizing_device_names_twice",
                   "sizing_axis_numbers_twice", "sizing_axis_names_twice",
                   "sizing_group_numbers_twice", "sizing_group_names_twice")

SENTENCES = {
    "zh-TW": {
        REBUILD_CONFIRMATION:
            "當您執行重新編譯操作，所有程式將重新編譯。\n"
            "這可能需要一些時間來完成操作。你要繼續嗎？",
        SAVE_NOTICE:
            "專案將被儲存。\n"
            "確定要繼續嗎？",
        IMPORT_DONE:
            "IEC 61131-10 XML 匯入已完成。\n"
            "有關詳細訊息請參照輸出標籤頁。",
        DELETE_QUESTION:
            "確定要刪除以下項嗎？",
        SAVE_ON_EXIT:
            "確定結束前儲存專案？",
        SELECTION_WRONG:
            "無法執行作業因為選取目標不正確。\n"
            "選取數據類型和所有成員或僅選取數據類型。",
        SIZING_CONFIRMATION:
            "電機選型工具結果檔案被匯入到目前控制器。\n"
            "匯入處理不能復原。\n"
            "確定要繼續嗎？",
        SIZING_DONE:
            "匯入完成。\n"
            "檢查EtherCAT和運動控制設定。",
        SIZING_DONE_SKIPPING:
            "匯入完成。\n"
            "因為匯入檔案無效，一些數據無法被匯入。\n"
            "參照輸出標籤頁的詳細訊息並檢查電機選型工具的設定。",
        "sizing_controller_errors":
            "因為目前控制器有錯誤，匯入無法執行。\n"
            "刪除EtherCAT從設備，軸設定，和/或軸組設定中的錯誤，然後重試。",
        "sizing_unreadable":
            "讀取檔案失敗。\n"
            "確認目前檔案被選取，然後重試。",
        "sizing_invalid":
            "因為檔案格式無效，讀取檔案失敗。\n"
            "確認目前檔案被選取，然後重試。",
        "sizing_system_error":
            "由於系統錯誤匯入檔案失敗。\n"
            "確認目前檔案被選取，然後重試。",
        "sizing_addresses_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的節點位址重複。\n"
            "檢查電機選型工具的設定。",
        "sizing_device_names_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的設備名稱重複。\n"
            "檢查電機選型工具的設定。",
        "sizing_axis_numbers_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的軸號重複。\n"
            "檢查電機選型工具的設定。",
        "sizing_axis_names_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的軸名稱重複。\n"
            "檢查電機選型工具的設定。",
        "sizing_group_numbers_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的組號重複。\n"
            "檢查電機選型工具的設定。",
        "sizing_group_names_twice":
            "匯入無法執行，因為電機選型工具結果檔案中的組名稱重複。\n"
            "檢查電機選型工具的設定。",
    },
    "en-US": {
        REBUILD_CONFIRMATION:
            "When you execute the Rebuild operation, all programs will "
            "be rebuilt.\n"
            "It may take time to complete the operation. Do you wish to "
            "continue?",
        SAVE_NOTICE:
            "The project will be saved.\n"
            "Do you want to continue?",
        IMPORT_DONE:
            "IEC 61131-10 XML Import is completed.\n"
            "Refer to the Output Tab Page for details.",
        DELETE_QUESTION:
            "Are you sure you wish to delete the following item?",
        SAVE_ON_EXIT:
            "Do you wish to save the Project before exiting?",
        SELECTION_WRONG:
            "The operation cannot be executed because the target is not "
            "selected correctly.\n"
            "Select the data type and all of its members or select the "
            "data type only.",
        SIZING_CONFIRMATION:
            "The Motor sizing tool results file is imported to the current Controller.\n"
            "The import processing cannot be undone.\n"
            "Do you want to continue?",
        SIZING_DONE:
            "Import completed.\n"
            "Check the EtherCAT and motion control settings.",
        SIZING_DONE_SKIPPING:
            "Import completed.\n"
            "Because the import file is invalid, some data cannot be imported.\n"
            "Refer to the Output Tab Page for details and check the settings of Motor sizing tool.",
        "sizing_controller_errors":
            "Import cannot be executed because the current Controller has errors.\n"
            "Remove the errors in the EtherCAT slaves, axis settings, and/or axes group settings, and try again.",
        "sizing_unreadable":
            "Failed to read the file.\n"
            "Confirm that the correct file is selected, and then try again.",
        "sizing_invalid":
            "Failed to read the file because the file format is invalid.\n"
            "Confirm that the correct file is selected, and then try again.",
        "sizing_system_error":
            "Failed to import the file due to a system error.\n"
            "Confirm that the correct file is selected, and then try again.",
        "sizing_addresses_twice":
            "Import cannot be executed because the node address in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
        "sizing_device_names_twice":
            "Import cannot be executed because the device name in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
        "sizing_axis_numbers_twice":
            "Import cannot be executed because the axis number in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
        "sizing_axis_names_twice":
            "Import cannot be executed because the axis name in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
        "sizing_group_numbers_twice":
            "Import cannot be executed because the group number in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
        "sizing_group_names_twice":
            "Import cannot be executed because the group name in the Motor sizing tool results file is duplicated.\n"
            "Check the settings of Motor sizing tool.",
    },
    "ja-JP": {
        REBUILD_CONFIRMATION:
            "[リビルド]を実行すると、すべてのプログラムが再ビルドされます。\n"
            "完了までは、時間がかかる場合があります。続けますか。",
        SAVE_NOTICE:
            "プロジェクトを保存します。\n"
            "よろしいですか?",
        IMPORT_DONE:
            "IEC 61131-10 XML インポートが完了しました。\n"
            "詳細は、アウトプットウィンドウを参照してください。",
        DELETE_QUESTION:
            "次の項目を削除してもよろしいですか？",
        SAVE_ON_EXIT:
            "終了する前にプロジェクトを保存しますか？",
        SELECTION_WRONG:
            "対象が正しく選択されていないため、操作は実行できません。\n"
            "データ型とデータ型のメンバをすべて選択するか、データ型のみ選択してください。",
        SIZING_CONFIRMATION:
            "現在選択中のコントローラにモータ選定ツール結果ファイルをインポートします。\n"
            "インポート処理は元に戻すことはできません。\n"
            "実行してもよろしいですか？",
        SIZING_DONE:
            "インポートが完了しました。\n"
            "EtherCAT設定、モーション制御設定を確認してください。",
        SIZING_DONE_SKIPPING:
            "インポートが完了しました。\n"
            "インポートファイルが不正なため、インポートできないデータが存在します。\n"
            "詳細については、アウトプットウィンドウを確認後、モータ選定ツールの設定を見直してください。",
        "sizing_controller_errors":
            "現在選択中のコントローラにエラーが存在するため、インポートが実行できません。\n"
            "EtherCATスレーブ、軸設定、軸グループ設定のエラーを修正後、再度、実行してください。",
        "sizing_unreadable":
            "ファイル読み込みに失敗しました。\n"
            "選択したファイルが正しいか確認後、再度、実行してください。",
        "sizing_invalid":
            "ファイルフォーマットが不正なため、読み込みに失敗しました。\n"
            "選択したファイルが正しいか確認後、再度、実行してください。",
        "sizing_system_error":
            "システムエラーが発生したため、インポートに失敗しました。\n"
            "選択したファイルが正しいか確認後、再度、実行してください。",
        "sizing_addresses_twice":
            "モータ選定ツール結果ファイル内のノードアドレスが重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
        "sizing_device_names_twice":
            "モータ選定ツール結果ファイル内のデバイス名が重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
        "sizing_axis_numbers_twice":
            "モータ選定ツール結果ファイル内の軸番号が重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
        "sizing_axis_names_twice":
            "モータ選定ツール結果ファイル内の軸名が重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
        "sizing_group_numbers_twice":
            "モータ選定ツール結果ファイル内の軸グループ番号が重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
        "sizing_group_names_twice":
            "モータ選定ツール結果ファイル内の軸グループ名が重複しているため、インポートを実行できません。\n"
            "モータ選定ツールの設定を見直してください。",
    },
    "zh-CN": {
        REBUILD_CONFIRMATION:
            "当您执行重新编译操作，所有程序将重新编译。\n"
            "这可能需要一些时间来完成操作。你要继续吗？",
        SAVE_NOTICE:
            "工程将被保存。\n"
            "确定要继续吗？",
        IMPORT_DONE:
            "IEC 61131-10 XML 导入已完成。\n"
            "有关详细信息请参照输出标签页。",
        DELETE_QUESTION:
            "确定要删除以下项吗？",
        SAVE_ON_EXIT:
            "确定退出前保存工程？",
        SELECTION_WRONG:
            "无法执行操作因为选择目标不正确。\n"
            "选择数据类型和所有成员或仅选择数据类型。",
        SIZING_CONFIRMATION:
            "电机选型工具结果文件被导入到当前控制器。\n"
            "导入处理不能撤销。\n"
            "确定要继续吗？",
        SIZING_DONE:
            "导入完成。\n"
            "检查EtherCAT和运动控制设置。",
        SIZING_DONE_SKIPPING:
            "导入完成。\n"
            "因为导入文件无效，一些数据无法被导入。\n"
            "参照输出标签页的详细信息并检查电机选型工具的设置。",
        "sizing_controller_errors":
            "因为当前控制器有错误，导入无法执行。\n"
            "删除EtherCAT从设备，轴设置，和/或轴组设置中的错误，然后重试。",
        "sizing_unreadable":
            "读取文件失败。\n"
            "确认当前文件被选中，然后重试。",
        "sizing_invalid":
            "因为文件格式无效，读取文件失败。\n"
            "确认当前文件被选中，然后重试。",
        "sizing_system_error":
            "由于系统错误导入文件失败。\n"
            "确认当前文件被选中，然后重试。",
        "sizing_addresses_twice":
            "导入无法执行，因为电机选型工具结果文件中的节点地址重复。\n"
            "检查电机选型工具的设置。",
        "sizing_device_names_twice":
            "导入无法执行，因为电机选型工具结果文件中的设备名称重复。\n"
            "检查电机选型工具的设置。",
        "sizing_axis_numbers_twice":
            "导入无法执行，因为电机选型工具结果文件中的轴号重复。\n"
            "检查电机选型工具的设置。",
        "sizing_axis_names_twice":
            "导入无法执行，因为电机选型工具结果文件中的轴名称重复。\n"
            "检查电机选型工具的设置。",
        "sizing_group_numbers_twice":
            "导入无法执行，因为电机选型工具结果文件中的组号重复。\n"
            "检查电机选型工具的设置。",
        "sizing_group_names_twice":
            "导入无法执行，因为电机选型工具结果文件中的组名称重复。\n"
            "检查电机选型工具的设置。",
    },
    "ko-KR": {
        REBUILD_CONFIRMATION:
            "리빌드를 실행했을 때, 모든 프로그램은 리빌드 될 것입니다.\n"
            "완료 될 때 까지 일정시간이 소요됩니다. 계속 진행하시겠습니까?",
        SAVE_NOTICE:
            "프로젝트가 저장됩니다.\n"
            "계속하시겠습니까?",
        IMPORT_DONE:
            "IEC 61131-10 XML 가져오기이 완료되었습니다.\n"
            "출력 탭 페이지에서 세부 내용을 참조하십시오.",
        DELETE_QUESTION:
            "다음 항목을 삭제하시겠습니까?",
        SAVE_ON_EXIT:
            "종료하기 전에 프로젝트를 저장하시겠습니까?",
        SELECTION_WRONG:
            "대상이 올바르게 선택되지 않았기 때문에 해당 작업을 실행할 수 없습니다.\n"
            "데이터 형식 및 모든 멤버를 선택하거나 데이터 형식만 선택하십시오.",
        SIZING_CONFIRMATION:
            "모터 사이징 툴 결과는 현재 컨트롤러에서 불러왔습니다.\n"
            "불러오기 과정은 되돌릴 수 없습니다.\n"
            "계속 진행하시겠습니까?",
        SIZING_DONE:
            "불러오기를 완료했습니다.\n"
            "EtherCAT과 모션 컨트롤 설정을 확인하십시오.",
        SIZING_DONE_SKIPPING:
            "불러오기를 완료했습니다.\n"
            "불러오기 파일이 유효하지 않아 몇 개의 데이터를 불러올 수 없습니다.\n"
            "출력 텝 페이지에서 상세 항목 및 모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_controller_errors":
            "현재 컨트롤러 에러로 불러오기를 실행 할 수 없습니다.\n"
            "EtherCAT 슬레이브, 축 설정, 축 그룹 설정 에러 제거하고 다시 시도하십시오.",
        "sizing_unreadable":
            "파일 읽기 실패 하였습니다.\n"
            "올바른 파일 선택을 확인하고 다시 시도해주십시오.",
        "sizing_invalid":
            "F파일 형식이 유효하지 않아 파일 읽기를 실패하였습니다.\n"
            "올바른 파일 선택을 확인하고 다시 시도해주십시오.",
        "sizing_system_error":
            "시스템 에러로 파일 불러오기 실패하였습니다.\n"
            "올바른 파일 선택을 확인하고 다시 시도해주십시오.",
        "sizing_addresses_twice":
            "모터 사이징 툴 결과 파일의 노드 주소가 중복이기 때문에 불러올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_device_names_twice":
            "모터 사이징 툴 결과 파일의 장치명이 중복이기 때문에 불어올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_axis_numbers_twice":
            "모터 사이징 툴 결과 파일의 축 번호가 중복이기 때문에 불러올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_axis_names_twice":
            "모터 사이징 툴 결과 파일의 축 이름이 중복이기 때문에 불러올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_group_numbers_twice":
            "모터 사이징 툴 결과 파일의 그룹 번호가 중복이기 때문에 불러올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.모터 사이징 툴 설정을 확인 하십시오.",
        "sizing_group_names_twice":
            "모터 사이징 툴 결과 파일의 그룹 이름이 중복이기 때문에 불러올 수 없습니다.\n"
            "모터 사이징 툴 설정을 확인 하십시오.",
    },
    "de-DE": {
        REBUILD_CONFIRMATION:
            "Bei Ausführung des Neuerstellungsvorgangs werden alle "
            "Programme neu erstellt.\n"
            "Dieser Vorgang kann einige Zeit in Anspruch nehmen. Möchten "
            "Sie fortfahren?",
        SAVE_NOTICE:
            "Das Projekt wird gespeichert.\n"
            "Möchten Sie fortfahren?",
        IMPORT_DONE:
            "IEC 61131-10 XML Importieren ist abgeschlossen.\n"
            "Details finden Sie auf der Registerseite „Ausgang“.",
        DELETE_QUESTION:
            "Möchten Sie das folgende Element wirklich löschen?",
        SAVE_ON_EXIT:
            "Möchten Sie das Projekt vor dem Beenden speichern?",
        SELECTION_WRONG:
            "Der Vorgang kann nicht ausgeführt werden, da das Ziel nicht "
            "ordnungsgemäß ausgewählt wurde.\n"
            "Wählen Sie den Datentyp und alle zugehörigen Mitglieder "
            "oder wählen Sie nur den Datentyp aus.",
        SIZING_CONFIRMATION:
            "Die Motor-Dimensionierungstool-Ergebnisdatei wird in den aktuellen Controller importiert.\n"
            "Die Importverarbeitung kann nicht rückgängig gemacht werden.\n"
            "Möchten Sie fortfahren?",
        SIZING_DONE:
            "Import abgeschlossen.\n"
            "Prüfen Sie die EtherCAT- und Motion-Control-Einstellungen.",
        SIZING_DONE_SKIPPING:
            "Import abgeschlossen.\n"
            "Da die Importdatei ungültig ist, können einige Daten nicht importiert werden.\n"
            "Details finden Sie auf der Registerseite 'Ausgang. Kontrollieren Sie auch die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_controller_errors":
            "Der Import kann nicht ausgeführt werden, da bei aktuellen Controller Fehler vorliegen.\n"
            "Beheben Sie die Fehler in den EtherCAT-Slaves, Achseinstellungen und/oder Achsengruppeneinstellungen, und versuchen Sie es erneut.",
        "sizing_unreadable":
            "Die Datei konnte nicht gelesen werden.\n"
            "Prüfen Sie, ob die richtige Datei ausgewählt wurde, und versuchen Sie es dann erneut.",
        "sizing_invalid":
            "Die Datei konnte nicht gelesen werden, da das Format ungültig ist.\n"
            "Prüfen Sie, ob die richtige Datei ausgewählt wurde, und versuchen Sie es dann erneut.",
        "sizing_system_error":
            "Die Datei konnte aufgrund eines Systemfehlers nicht importiert werden.\n"
            "Prüfen Sie, ob die richtige Datei ausgewählt wurde, und versuchen Sie es dann erneut.",
        "sizing_addresses_twice":
            "Der Import kann nicht ausgeführt werden, da die Teilnehmeradresse in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_device_names_twice":
            "Der Import kann nicht ausgeführt werden, da der Gerätename in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_axis_numbers_twice":
            "Der Import kann nicht ausgeführt werden, da die Achsennummer in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_axis_names_twice":
            "Der Import kann nicht ausgeführt werden, da der Achsenname in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_group_numbers_twice":
            "Der Import kann nicht ausgeführt werden, da die Gruppennummer in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
        "sizing_group_names_twice":
            "Der Import kann nicht ausgeführt werden, da der Gruppenname in der Motor-Dimensionierungstool-Ergebnisdatei doppelt vorhanden ist.\n"
            "Prüfen Sie die Einstellungen des Motor-Dimensionierungstools.",
    },
    "fr-FR": {
        REBUILD_CONFIRMATION:
            "Quand vous exécutez une régénération, tous les programmes "
            "sont régénérés.\n"
            "L’exécution de l’opération peut prendre un certain temps. "
            "Souhaitez-vous continuer ?",
        SAVE_NOTICE:
            "Le projet sera sauvegardé.\n"
            "Voulez-vous continuer ?",
        IMPORT_DONE:
            "IEC 61131-10 XML Importer est terminé.\n"
            "Reportez-vous à la page de l’onglet Sortie pour plus de "
            "détails.",
        DELETE_QUESTION:
            "Êtes-vous sûr de vouloir supprimer l'élément suivant ?",
        SAVE_ON_EXIT:
            "Voulez-vous sauvegarder le projet avant de quitter ?",
        SELECTION_WRONG:
            "L'opération ne peut pas être exécutée, car la cible n'est "
            "pas correctement sélectionnée.\n"
            "Sélectionnez le type de données et tous ses membres ou "
            "sélectionnez uniquement le type de données.",
        SIZING_CONFIRMATION:
            "Le fichier de résultats de l'outil de dimensionnement du moteur est importé vers le contrôleur actuel.\n"
            "Le processus d'importation ne peut pas être annulé.\n"
            "Voulez-vous continuer\xa0?",
        SIZING_DONE:
            "Importation terminée.\n"
            "Vérifiez les paramètres EtherCAT et de contrôle de mouvement.",
        SIZING_DONE_SKIPPING:
            "Importation terminée.\n"
            "Comme le fichier d'importation n'est pas valide, certaines données n'ont pas pu être importées.\n"
            "Consultez la page de l'onglet de sortie pour obtenir des détails et vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_controller_errors":
            "L'importation n'a pas pu être exécutée, car le contrôleur actuel comporte des erreurs.\n"
            "Supprimez les erreurs dans les esclaves EtherCAT, les paramètres d'axes et/ou les paramètres de groupes d'axes, puis réessayez.",
        "sizing_unreadable":
            "Échec de lecture du fichier.\n"
            "Confirmez la sélection du fichier correct, puis réessayez.",
        "sizing_invalid":
            "Échec de lecture du fichier pour cause de format de fichier non valide.\n"
            "Confirmez la sélection du fichier correct, puis réessayez.",
        "sizing_system_error":
            "L'importation du fichier a échoué à cause d'une erreur système.\n"
            "Confirmez la sélection du fichier correct, puis réessayez.",
        "sizing_addresses_twice":
            "L'importation n'a pas pu être exécutée, car l'adresse de nœud dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliquée.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_device_names_twice":
            "L'importation n'a pas pu être exécutée, car le nom de périphérique dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliqué.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_axis_numbers_twice":
            "L'importation n'a pas pu être exécutée, car le numéro d'axe dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliqué.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_axis_names_twice":
            "L'importation n'a pas pu être exécutée, car le nom d'axe dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliqué.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_group_numbers_twice":
            "L'importation n'a pas pu être exécutée, car le numéro de groupe dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliqué.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
        "sizing_group_names_twice":
            "L'importation n'a pas pu être exécutée, car le nom de groupe dans le fichier de résultats de l'outil de dimensionnement du moteur est dupliqué.\n"
            "Vérifiez les paramètres de l'outil de dimensionnement du moteur.",
    },
    "es-ES": {
        REBUILD_CONFIRMATION:
            "Cuando ejecute la operación de volver a crear, se generarán "
            "de nuevo todos los programas.\n"
            "Es posible que la operación tarde algún tiempo en "
            "completarse. ¿Desea continuar?",
        SAVE_NOTICE:
            "El proyecto se guardará.\n"
            "¿Desea continuar?",
        IMPORT_DONE:
            "IEC 61131-10 XML Importar se ha completado.\n"
            "Consulte la página Salida para obtener más información.",
        DELETE_QUESTION:
            "¿Seguro que desea eliminar el siguiente elemento?",
        SAVE_ON_EXIT:
            "¿Desea guardar el proyecto antes de salir?",
        SELECTION_WRONG:
            "La operación no se puede ejecutar porque no se ha "
            "seleccionado correctamente el destino.\n"
            "Seleccione el tipo de datos y todos sus miembros o "
            "seleccione solo el tipo de datos.",
        SIZING_CONFIRMATION:
            "El archivo de resultados de la herramienta de dimensionamiento de motor se importa en el controlador actual.\n"
            "El proceso de importación no puede deshacerse.\n"
            "¿Desea continuar?",
        SIZING_DONE:
            "Importación finalizada.\n"
            "Compruebe los ajustes de control de movimiento y EtherCAT.",
        SIZING_DONE_SKIPPING:
            "Importación finalizada.\n"
            "Como el archivo de importación no es válido, algunos datos no pueden importarse.\n"
            "Consulte la página Salida para ver más detalles y compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_controller_errors":
            "No se puede ejecutar la importación porque el controlador actual tiene errores.\n"
            "Elimine los errores de los esclavos EtherCAT, ajustes de eje, y/o ajustes de grupo de ejes, y vuelva a intentarlo.",
        "sizing_unreadable":
            "Error al leer el archivo.\n"
            "Confirme que se ha seleccionado el archivo correcto y vuelva a intentarlo.",
        "sizing_invalid":
            "Error al leer el archivo porque su formato no es válido.\n"
            "Confirme que se ha seleccionado el archivo correcto y vuelva a intentarlo.",
        "sizing_system_error":
            "Error al importar el archivo por un error del sistema.\n"
            "Confirme que se ha seleccionado el archivo correcto y vuelva a intentarlo.",
        "sizing_addresses_twice":
            "No se puede realizar la importación porque la dirección de nodo del archivo de resultados de la herramienta de dimensionamiento de motor está duplicada.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_device_names_twice":
            "No se puede realizar la importación porque el nombre de dispositivo del archivo de resultados de la herramienta de dimensionamiento de motor está duplicado.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_axis_numbers_twice":
            "No se puede realizar la importación porque el número de eje del archivo de resultados de la herramienta de dimensionamiento de motor está duplicado.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_axis_names_twice":
            "No se puede realizar la importación porque el nombre de eje del archivo de resultados de la herramienta de dimensionamiento de motor está duplicado.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_group_numbers_twice":
            "No se puede realizar la importación porque el número de grupo del archivo de resultados de la herramienta de dimensionamiento de motor está duplicado.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
        "sizing_group_names_twice":
            "No se puede realizar la importación porque el nombre de grupo del archivo de resultados de la herramienta de dimensionamiento de motor está duplicado.\n"
            "Compruebe los ajustes de la herramienta de dimensionamiento de motor.",
    },
    "it-IT": {
        REBUILD_CONFIRMATION:
            "Quando si esegue l'operazione di ricompilazione, tutti i "
            "programmi vengono ricompilati.\n"
            "Il completamento dell'operazione potrebbe richiedere alcuni "
            "minuti. Continuare?",
        SAVE_NOTICE:
            "Il progetto verrà salvato.\n"
            "Continuare?",
        IMPORT_DONE:
            "IEC 61131-10 XML Importa completato.\n"
            "Per ulteriori informazioni, consultare la scheda Risultati.",
        DELETE_QUESTION:
            "Eliminare il seguente elemento?",
        SAVE_ON_EXIT:
            "Salvare il progetto prima di chiudere?",
        SELECTION_WRONG:
            "Impossibile eseguire l'operazione perché la destinazione "
            "non è stata selezionata correttamente.\n"
            "Selezionare il tipo di dati e tutti i relativi membri "
            "oppure selezionare solo il tipo di dati.",
        SIZING_CONFIRMATION:
            "Il file dei risultati dello strumento di dimensionamento Motor verrà importato nel controllore corrente.\n"
            "L'importazione non potrà essere annullata.\n"
            "Continuare?",
        SIZING_DONE:
            "Importazione completata.\n"
            "Verificare le impostazioni EtherCAT e di controllo del movimento.",
        SIZING_DONE_SKIPPING:
            "Importazione completata.\n"
            "Poiché il file di importazione non è valido, non è stato possibile importare alcuni dati.\n"
            "Per informazioni, vedere la scheda Risultati e verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_controller_errors":
            "Impossibile eseguire l'importazione a causa di errori del controllore corrente.\n"
            "Eliminare gli errori negli slave EtherCAT, nelle impostazioni degli assi e/o dei gruppi di assi e riprovare.",
        "sizing_unreadable":
            "Impossibile leggere il file.\n"
            "Verificare di avere selezionato il file corretto e riprovare.",
        "sizing_invalid":
            "Impossibile leggere il file poiché il formato non è valido.\n"
            "Verificare di avere selezionato il file corretto e riprovare.",
        "sizing_system_error":
            "Impossibile importare il file a causa di un errore di sistema.\n"
            "Verificare di avere selezionato il file corretto e riprovare.",
        "sizing_addresses_twice":
            "Impossibile eseguire l'importazione poiché l'indirizzo del nodo nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_device_names_twice":
            "Impossibile eseguire l'importazione poiché il nome dispositivo nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_axis_numbers_twice":
            "Impossibile eseguire l'importazione poiché il numero asse nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_axis_names_twice":
            "Impossibile eseguire l'importazione poiché il nome asse nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_group_numbers_twice":
            "Impossibile eseguire l'importazione poiché il numero gruppo nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
        "sizing_group_names_twice":
            "Impossibile eseguire l'importazione poiché il nome gruppo nel file dei risultati dello strumento di dimensionamento Motor è duplicato.\n"
            "Verificare le impostazioni dello strumento di dimensionamento Motor.",
    },
}


def plain(text):
    """A message's text with the differences that mean nothing taken out.

    The IDE ends its lines both ways, in one and the same language.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    return "\n".join(line.rstrip() for line in lines).strip()


_MEANINGS = {plain(sentence): meaning
             for sentences in SENTENCES.values()
             for meaning, sentence in sentences.items()}


# What the IDE's progress windows say that hold no progress bar: the sizing
# tool import's.
PROGRESS_SAYINGS = {
    "zh-TW": ("匯入...",),
    "en-US": ("Importing...",),
    "ja-JP": ("インポートしています...",),
    "zh-CN": ("导入...",),
    "ko-KR": ("불러오는 중...",),
    "de-DE": ("Importieren...",),
    "fr-FR": ("Importation...",),
    "es-ES": ("Importando...",),
    "it-IT": ("Importazione in corso...",),
}


def is_progress(text):
    return any(plain(text) == saying for sayings in PROGRESS_SAYINGS.values()
               for saying in sayings)


# A sentence with places in it for what it is about, in every display
# language, as the IDE's language files have it: SizingToolImporter's
# ConfirmControllerMessage, which names the project's controller and its
# version and then the file's. English and Japanese have it twice, with
# either name of the tool. Measured in Traditional Chinese on 1.63 (SPEC
# 9.1 F105).
SIZING_OTHER_CONTROLLER = "sizing_other_controller"
TEMPLATES = {SIZING_OTHER_CONTROLLER: (
    "目前控制器與電機選型工具結果檔案中的控制器不同。\n"
    "目前控制器:{0} 版本{1}\n"
    "電機選型工具結果檔案中的控制器:{2} 版本{3}\n\n"
    "確定要繼續匯入嗎？",
    "The current Controller is different from the Controller in the Motor "
    "sizing tool results file.\n"
    "Current Controller : {0} Ver.{1}\n"
    "Controller in the Motor sizing tool results file : {2} Ver.{3}\n\n"
    "Do you want to continue the import?",
    "The current Controller is different from the Controller in the "
    "Mechatronics Sizing Tool results file.\n"
    "Current Controller : {0} Ver.{1}\n"
    "Controller in the Mechatronics Sizing Tool results file : {2} "
    "Ver.{3}\n\n"
    "Do you want to continue the import?",
    "現在選択中のコントローラとモータ選定ツール結果ファイル内のコントローラが違います。\n"
    "　　現在選択中のコントローラ : {0} Ver.{1}\n"
    "　　モータ選定ツール結果ファイル : {2} Ver.{3}\n\n"
    "インポートを継続しますか？",
    "現在選択中のコントローラとMechatronics Sizing Tool結果ファイル内のコントローラが違います。\n"
    "　　現在選択中のコントローラ : {0} Ver.{1}\n"
    "　　Mechatronics Sizing Tool結果ファイル : {2} Ver.{3}\n\n"
    "インポートを継続しますか？",
    "当前控制器与电机选型工具结果文件中的控制器不同。\n"
    "当前控制器:{0} 版本{1}\n"
    "电机选型工具结果文件中的控制器:{2} 版本{3}\n\n"
    "确定要继续导入吗？",
    "모터 사이징 툴 결과 파일이 있는 컨트롤러와 현재 컨트롤러가 다릅니다.\n"
    "현재 컨트롤러 : {0} Ver.{1}\n"
    "모터 사이징 툴 결과 파일의 컨트롤러 : {2} Ver.{3}\n\n"
    "불러오기를 계속 진행하시겠습니까?",
    "Der aktuelle Controller unterscheidet sich vom Controller in der "
    "Motor-Dimensionierungstool-Ergebnisdatei.\n"
    "Aktueller Controller: {0} Ver. {1}\n"
    "Controller in der Motor-Dimensionierungstool-Ergebnisdatei: {2} "
    "Ver.{3}\n\n"
    "Möchten Sie den Import fortsetzen?",
    "Le contrôleur actuel est différent de celui du fichier de résultats de "
    "l'outil de dimensionnement du moteur.\n"
    "Contrôleur actuel : {0} Ver.{1}\n"
    "Contrôleur du fichier de résultats de l'outil de dimensionnement du "
    "moteur : {2} Ver.{3}\n\n"
    "Voulez-vous continuer l'importation ?",
    "El controlador actual no es igual que el del archivo de resultados de "
    "la herramienta de dimensionamiento de motor.\n"
    "Controlador actual: {0} Ver.{1}\n"
    "Controlador del archivo de resultados de la herramienta de "
    "dimensionamiento de motor: {2} Ver.{3}\n\n"
    "¿Desea continuar con la importación?",
    "Il controllore corrente è diverso da quello del file dei risultati "
    "dello strumento di dimensionamento Motor.\n"
    "Controllore corrente: {0} Ver.{1}\n"
    "Controllore del file dei risultati dello strumento di dimensionamento "
    "Motor: {2} Ver.{3}\n\n"
    "Continuare l'importazione?",
)}


def _pattern(template):
    """A sentence with places as an expression that reads them back."""
    parts = re.split(r"\{(\d)\}", plain(template))
    return re.compile("".join(
        re.escape(part) if index % 2 == 0 else "(?P<p%s>.+?)" % part
        for index, part in enumerate(parts)))


_TEMPLATED = [(meaning, _pattern(template))
              for meaning, templates in TEMPLATES.items()
              for template in templates]


def filled(text):
    """(meaning, what stands in its places, in their order) of a message
    that is one of the sentences with places, whole; else None."""
    said = plain(text)
    for meaning, pattern in _TEMPLATED:
        found = pattern.fullmatch(said)
        if found:
            return meaning, tuple(found.group("p%d" % index) for index
                                  in range(len(found.groupdict())))
    return None


def meaning_of(text):
    """What a message says, when it is one of the sentences; else None.

    The whole text has to be the sentence: a message that only contains it
    says something more, and that something has not been read.
    """
    found = _MEANINGS.get(plain(text))
    if found is None:
        with_places = filled(text)
        return with_places[0] if with_places else None
    return found
