import pandas as pd
df = pd.read_excel('Indiviual Time Table.xlsx', header=None)
rows=[]
current_staff=None
time_slots=[]
for i,row in df.iterrows():
    val = str(row[1]).strip() if pd.notna(row[1]) else ""
    if val in ['nan','']: continue
    if any(val.startswith(p) for p in ['Mrs','Mr','Ms','Miss','Dr']):
        name = val.split('=')[0].split('-')[0].strip()
        for p in ['Mrs.','Mrs','Mr.','Mr','Ms.','Ms','Miss.','Miss','Dr.','Dr']:
            if name.startswith(p):
                name=name[len(p):].strip(); break
        current_staff=name; continue
    if val=='DAY':
        time_slots=[str(x).strip() for x in row[2:].tolist() if pd.notna(x)]; continue
    if val in ['MON','TUE','WED','THU','FRI','SAT'] and current_staff:
        for idx,cell in enumerate(row[2:].tolist()):
            if idx < len(time_slots) and pd.notna(cell):
                subj=str(cell).strip()
                if subj.upper()=='RECESS' or subj=='': continue
                rows.append([current_staff, val, time_slots[idx], subj])

out=pd.DataFrame(rows, columns=['staff_name','day','period_time','subject_class'])
out.to_excel('Converted_Timetable_Upload.xlsx', index=False)
print(f"Done! {len(out)} rows, {out['staff_name'].nunique()} staff")