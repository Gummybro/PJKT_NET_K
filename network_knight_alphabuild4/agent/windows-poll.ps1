param([string]$CursorFile)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot '../backend/collector/windows-event.ps1')
$saved=Get-Content -LiteralPath $CursorFile -Raw | ConvertFrom-Json
$cursors=@{}; foreach($p in $saved.PSObject.Properties){$cursors[$p.Name]=[long]$p.Value}
$events=@();$problems=@()
foreach($name in @('Security','System','Application','Microsoft-Windows-Windows Defender/Operational')){
 try{
  $latest=Get-WinEvent -LogName $name -MaxEvents 1 -ErrorAction Stop
  if(!$cursors.ContainsKey($name)){$cursors[$name]=[Math]::Max(0,[long]$latest.RecordId-50)}
  if([long]$latest.RecordId -lt $cursors[$name]){$cursors[$name]=0;$problems+="$name record counter reset; collection restarted"}
  $records=@()
  try{$records=@(Get-WinEvent -LogName $name -FilterXPath "*[System[(EventRecordID > $($cursors[$name]))]]" -Oldest -MaxEvents 100 -ErrorAction Stop)}
  catch{if($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*'){throw}}
  foreach($record in $records){
   $e=ConvertFrom-KnightWindowsEvent -Event $record -Channel $name
   $e.details['raw_xml']=$record.ToXml()
   $events+=,$e
  }
  if($records.Count){$cursors[$name]=[long]$records[-1].RecordId}
 }catch{$problems+="$name : $($_.Exception.Message)"}
}
@{events=@($events);cursors=$cursors;problems=@($problems)}|ConvertTo-Json -Depth 12 -Compress
