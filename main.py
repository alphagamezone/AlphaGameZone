import os, sqlite3, time, math, hashlib, hmac
from datetime import date, datetime
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner

BG='#101827'; PANEL='#1D2B40'; ACCENT='#29B6F6'; GREEN='#16834A'; RED='#B3261E'; WHITE='#FFFFFF'; MUTED='#AAB9D0'
DB=os.path.join(App.get_running_app().user_data_dir if App.get_running_app() else '.', 'alpha_game_zone.db')
GAME_PRICE=20; REMINDER_SECONDS=600; GTA_RATE_PER_MINUTE=1.5

def today(): return str(date.today())
def money(v): return f'{float(v or 0):,.2f}'.rstrip('0').rstrip('.')

class AlphaApp(App):
    def build(self):
        self.title='ALPHA GAME ZONE'
        self.con=sqlite3.connect(os.path.join(self.user_data_dir,'alpha_game_zone.db'))
        self.cur=self.con.cursor(); self.init_db()
        active=self.cur.execute("SELECT id,employee FROM shifts WHERE status='OPEN' ORDER BY id DESC LIMIT 1").fetchone()
        self.current_shift_id=active[0] if active else None; self.current_employee=active[1] if active else ''; self.last_action=None
        self.ps={n:{'games':0,'running':False,'deadline':None,'prompted':False} for n in range(1,6)}
        self.gta={}; self.gta_ps=None
        self.rootbox=BoxLayout(orientation='vertical',spacing=dp(8),padding=dp(10))
        self.rootbox.background_color=get_color_from_hex(BG)
        Clock.schedule_interval(self.tick, .5)
        if self.setting('admin_password_hash'): self.login_screen()
        else: self.dashboard()
        return self.rootbox

    def init_db(self):
        c=self.cur
        c.execute('CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY,day TEXT,ps4 INTEGER,games INTEGER,received INTEGER,voided INTEGER DEFAULT 0,shift_id INTEGER)')
        c.execute('CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,day TEXT,reason TEXT,amount REAL,voided INTEGER DEFAULT 0)')
        c.execute('CREATE TABLE IF NOT EXISTS gta_income(id INTEGER PRIMARY KEY,day TEXT,ps4 INTEGER,game_name TEXT,minutes REAL,amount REAL,voided INTEGER DEFAULT 0,shift_id INTEGER)')
        c.execute('CREATE TABLE IF NOT EXISTS shifts(id INTEGER PRIMARY KEY,day TEXT,employee TEXT,start_time TEXT,end_time TEXT,status TEXT DEFAULT "OPEN")')
        c.execute('CREATE TABLE IF NOT EXISTS daily_settlements(day TEXT PRIMARY KEY,cash REAL DEFAULT 0,transfer REAL DEFAULT 0,unpaid REAL DEFAULT 0,updated_at TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS debt_payments(id INTEGER PRIMARY KEY,day TEXT,amount REAL,method TEXT,note TEXT DEFAULT "",created_at TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS app_settings(key TEXT PRIMARY KEY,value TEXT NOT NULL)')
        self.con.commit()
    def setting(self,k):
        r=self.cur.execute('SELECT value FROM app_settings WHERE key=?',(k,)).fetchone(); return r[0] if r else None
    def set_setting(self,k,v): self.cur.execute('INSERT OR REPLACE INTO app_settings VALUES(?,?)',(k,v)); self.con.commit()
    def hashpw(self,s): return hashlib.sha256(s.encode()).hexdigest()
    def clear(self): self.rootbox.clear_widgets()
    def label(self,s,size=16,color=WHITE,height=None):
        return Label(text=str(s),font_size=sp(size),color=get_color_from_hex(color),size_hint_y=None,height=dp(height or max(30,size*2)),halign='left',valign='middle')
    def btn(self,s,fn,color=PANEL,height=48):
        b=Button(text=s,size_hint_y=None,height=dp(height),background_normal='',background_color=get_color_from_hex(color),color=get_color_from_hex(WHITE),font_size='15sp')
        b.bind(on_release=lambda *_:fn()); return b
    def field(self,hint, password=False):
        return TextInput(hint_text=hint,password=password,multiline=False,size_hint_y=None,height=dp(48),font_size='16sp')
    def popup(self,title,content,buttons=None):
        box=BoxLayout(orientation='vertical',spacing=dp(10),padding=dp(12)); box.add_widget(content)
        if buttons:
            row=BoxLayout(size_hint_y=None,height=dp(46),spacing=dp(8))
            for name,fn in buttons: row.add_widget(self.btn(name,fn))
            box.add_widget(row)
        p=Popup(title=title,content=box,size_hint=(.92,.55)); p.open(); return p
    def ask(self,title,hint,callback,password=False):
        inp=self.field(hint,password)
        p=None
        def ok():
            val=inp.text.strip(); p.dismiss(); callback(val)
        p=self.popup(title,inp,[('CANCEL',lambda:p.dismiss()),('SAVE',ok)])
    def login_screen(self):
        self.clear(); self.rootbox.add_widget(self.label('ALPHA GAME ZONE',26,ACCENT,55)); self.rootbox.add_widget(self.label('Administrator login'))
        pw=self.field('Admin password',True); self.rootbox.add_widget(pw)
        self.rootbox.add_widget(self.btn('LOGIN',lambda:self.login(pw.text),ACCENT))
    def login(self,p):
        if hmac.compare_digest(self.hashpw(p),self.setting('admin_password_hash')): self.dashboard()
        else: self.notice('Access denied','Incorrect password.')
    def dashboard(self):
        self.clear(); self.rootbox.add_widget(self.label('ALPHA GAME ZONE',24,ACCENT,42))
        today_income,today_expense=self.totals(today()); all_income,all_expense=self.totals()
        self.rootbox.add_widget(self.label(f'TODAY\nIncome: {money(today_income)} Birr    Expense: {money(today_expense)} Birr\nNet profit: {money(today_income-today_expense)} Birr',15,MUTED,65))
        self.rootbox.add_widget(self.label(f'ALL-TIME: Income {money(all_income)} • Expense {money(all_expense)} • Net {money(all_income-all_expense)} Birr',12,MUTED,30))
        if self.current_shift_id: shift=f'ACTIVE SHIFT: {self.current_employee}  #{self.current_shift_id}'
        else: shift='NO ACTIVE SHIFT — START SHIFT TO RECORD INCOME'
        self.rootbox.add_widget(self.label(shift,14,GREEN if self.current_shift_id else RED,38))
        sc=ScrollView(); body=BoxLayout(orientation='vertical',spacing=dp(8),size_hint_y=None); body.bind(minimum_height=body.setter('height'))
        row=GridLayout(cols=2,spacing=dp(7),size_hint_y=None,height=dp(100))
        row.add_widget(self.btn('START SHIFT',self.start_shift,GREEN)); row.add_widget(self.btn('END SHIFT',self.end_shift,RED)); body.add_widget(row)
        body.add_widget(self.label('PLAYSTATION CONTROL',18,ACCENT,36))
        for n in range(1,6):
            st=self.ps[n]; status='RUNNING' if st['running'] else 'STOPPED'
            line=BoxLayout(size_hint_y=None,height=dp(82),spacing=dp(6))
            info=BoxLayout(orientation='vertical'); info.add_widget(self.label(f'PS4 {n}  •  {status}',16,GREEN if st['running'] else MUTED,34)); info.add_widget(self.label(f"Games this shift: {st['games']}   {self.timer_text(n)}",12,MUTED,28)); line.add_widget(info)
            line.add_widget(self.btn('START / +20',lambda x=n:self.start_game(x),GREEN,66)); line.add_widget(self.btn('STOP',lambda x=n:self.stop_ps(x),RED,66)); body.add_widget(line)
        body.add_widget(self.label('MANAGEMENT',18,ACCENT,36))
        for title,fn in [('GTA TIMER',self.gta_screen),('MANUAL GAME ENTRY',self.manual_entry),('ADD EXPENSE',self.expense_screen),('PAYMENT SETTLEMENT',self.settlement_screen),('COLLECT DEBT',self.debt_screen),('INCOME & EXPENSE HISTORY',self.history_screen),('REPORTS',self.report_screen),('MONTHLY / YEARLY REPORTS',self.period_report_screen),('UNDO LAST INCOME',self.undo_last),('EMPLOYEE / SHIFT HISTORY',self.shift_history),('ADMIN PASSWORD',self.password_screen),('BACKUP DATABASE',self.backup_info)]: body.add_widget(self.btn(title,fn))
        sc.add_widget(body); self.rootbox.add_widget(sc)
    def totals(self, day=None):
        where=' AND day=?' if day else ''
        args=(day,) if day else ()
        a=self.cur.execute('SELECT COALESCE(SUM(received),0) FROM records WHERE COALESCE(voided,0)=0'+where,args).fetchone()[0]
        b=self.cur.execute('SELECT COALESCE(SUM(amount),0) FROM gta_income WHERE voided=0'+where,args).fetchone()[0]
        e=self.cur.execute('SELECT COALESCE(SUM(amount),0) FROM expenses WHERE COALESCE(voided,0)=0'+where,args).fetchone()[0]
        return float(a or 0)+float(b or 0),float(e or 0)
    def notice(self,t,m): self.popup(t,self.label(m,15,WHITE,90),[('OK',lambda:None)])
    def require_shift(self):
        if not self.current_shift_id: self.notice('Shift required','Start a shift before recording game income.'); return False
        return True
    def start_shift(self):
        if self.current_shift_id: return self.notice('Shift','A shift is already active.')
        self.ask('Start shift','Employee name',self._start_shift)
    def _start_shift(self,name):
        if not name: return
        now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.cur.execute('INSERT INTO shifts(day,employee,start_time,status) VALUES(?,?,?,?)',(today(),name,now,'OPEN')); self.con.commit()
        self.current_shift_id=self.cur.lastrowid; self.current_employee=name
        for x in self.ps.values(): x.update(games=0,running=False,deadline=None,prompted=False)
        self.dashboard()
    def start_game(self,n):
        if not self.require_shift(): return
        self.cur.execute('INSERT INTO records(day,ps4,games,received,voided,shift_id) VALUES(?,?,1,?,0,?)',(today(),n,GAME_PRICE,self.current_shift_id)); self.con.commit(); self.last_action=('records',self.cur.lastrowid)
        self.ps[n]['games']+=1; self.ps[n].update(running=True,deadline=time.monotonic()+REMINDER_SECONDS,prompted=False); self.dashboard()
    def stop_ps(self,n): self.ps[n].update(running=False,deadline=None,prompted=False); self.dashboard()
    def timer_text(self,n):
        d=self.ps[n]['deadline']; return ('Next reminder '+time.strftime('%M:%S',time.gmtime(max(0,d-time.monotonic())))) if d else 'Timer stopped'
    def tick(self,dt):
        for n,s in self.ps.items():
            if s['running'] and s['deadline'] and time.monotonic()>=s['deadline'] and not s['prompted']:
                s['prompted']=True
                content=self.label(f'PS4 {n}: 10 minutes passed. Add another 20 Birr game?',15,WHITE,65)
                self.popup('10-minute reminder',content,[('STOP',lambda x=n:self.stop_ps(x)),('ADD +20',lambda x=n:self.start_game(x))])
    def end_shift(self):
        if not self.current_shift_id: return self.notice('Shift','There is no active shift.')
        self.ask('End shift','Type END to confirm',lambda v:self._end_shift() if v.upper()=='END' else None)
    def _end_shift(self):
        for n in range(1,6): self.ps[n].update(running=False,deadline=None,prompted=False)
        now=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        for n,(name,start) in list(self.gta.items()): self.save_gta(n,name,start)
        self.cur.execute("UPDATE shifts SET end_time=?,status='CLOSED' WHERE id=?",(now,self.current_shift_id)); self.con.commit()
        self.current_shift_id=None; self.current_employee=''; self.dashboard()
    def manual_entry(self):
        if not self.require_shift(): return
        box=BoxLayout(orientation='vertical',spacing=dp(6)); ps=Spinner(text='1',values=['1','2','3','4','5'],size_hint_y=None,height=dp(46)); games=self.field('Number of games'); amount=self.field('Money received (Birr)')
        for w in [ps,games,amount]: box.add_widget(w)
        p=None
        def save():
            try: g=int(games.text); a=float(amount.text); assert g>0 and a>=0
            except: return self.notice('Invalid input','Enter valid games and amount.')
            self.cur.execute('INSERT INTO records(day,ps4,games,received,voided,shift_id) VALUES(?,?,?,?,0,?)',(today(),int(ps.text),g,a,self.current_shift_id)); self.con.commit(); self.last_action=('records',self.cur.lastrowid); p.dismiss(); self.dashboard()
        p=self.popup('Manual entry',box,[('CANCEL',lambda:p.dismiss()),('SAVE',save)])
    def gta_screen(self):
        if not self.require_shift(): return
        box=BoxLayout(orientation='vertical',spacing=dp(8)); ps=Spinner(text='1',values=['1','2','3','4','5'],size_hint_y=None,height=dp(46)); name=self.field('Game name')
        box.add_widget(ps); box.add_widget(name); box.add_widget(self.label(f'Rate: {GTA_RATE_PER_MINUTE} Birr / minute',13,MUTED))
        p=None
        def start():
            n=int(ps.text)
            if n in self.gta or not name.text.strip(): return self.notice('GTA','This PS4 is already running or game name is empty.')
            self.gta[n]=(name.text.strip(),time.monotonic()); p.dismiss(); self.notice('GTA timer',f'PS4 {n} timer started.')
        def finish():
            n=int(ps.text)
            if n not in self.gta: return self.notice('GTA','Start the timer first.')
            nm,st=self.gta.pop(n); self.save_gta(n,nm,st); p.dismiss(); self.dashboard()
        p=self.popup('GTA timer',box,[('START',start),('FINISH & SAVE',finish)])
    def save_gta(self,n,name,start):
        mins=math.ceil(max(1,time.monotonic()-start)/60); amount=round(mins*GTA_RATE_PER_MINUTE,2)
        self.cur.execute('INSERT INTO gta_income(day,ps4,game_name,minutes,amount,voided,shift_id) VALUES(?,?,?,?,?,0,?)',(today(),n,name,mins,amount,self.current_shift_id)); self.con.commit(); self.last_action=('gta_income',self.cur.lastrowid)
    def expense_screen(self):
        box=BoxLayout(orientation='vertical',spacing=dp(7)); reason=self.field('Expense reason'); amount=self.field('Amount in Birr')
        box.add_widget(reason); box.add_widget(amount); p=None
        def save():
            try: a=float(amount.text); assert reason.text.strip() and a>0
            except: return self.notice('Expense','Enter a reason and positive amount.')
            self.cur.execute('INSERT INTO expenses(day,reason,amount) VALUES(?,?,?)',(today(),reason.text.strip(),a)); self.con.commit(); p.dismiss(); self.dashboard()
        p=self.popup('Add expense',box,[('CANCEL',lambda:p.dismiss()),('SAVE',save)])
    def settlement_screen(self):
        box=BoxLayout(orientation='vertical',spacing=dp(6)); cash=self.field('Cash amount'); transfer=self.field('Transfer amount'); unpaid=self.field('Unpaid amount')
        for w in (cash,transfer,unpaid): box.add_widget(w)
        p=None
        def save():
            try: vals=[float(x.text or 0) for x in (cash,transfer,unpaid)]; assert min(vals)>=0
            except: return self.notice('Settlement','Enter valid non-negative amounts.')
            self.cur.execute('INSERT OR REPLACE INTO daily_settlements(day,cash,transfer,unpaid,updated_at) VALUES(?,?,?,?,?)',(today(),*vals,datetime.now().isoformat())); self.con.commit(); p.dismiss(); self.dashboard()
        p=self.popup('Daily payment settlement',box,[('CANCEL',lambda:p.dismiss()),('SAVE',save)])
    def debt_screen(self):
        owed=self.cur.execute('SELECT COALESCE(SUM(unpaid),0) FROM daily_settlements').fetchone()[0]; paid=self.cur.execute('SELECT COALESCE(SUM(amount),0) FROM debt_payments').fetchone()[0]; balance=max(0,float(owed or 0)-float(paid or 0))
        box=BoxLayout(orientation='vertical',spacing=dp(7)); box.add_widget(self.label(f'Outstanding debt: {money(balance)} Birr',17,ACCENT)); amount=self.field('Payment amount'); method=Spinner(text='CASH',values=['CASH','TRANSFER'],size_hint_y=None,height=dp(46)); note=self.field('Note / customer (optional)'); box.add_widget(amount); box.add_widget(method); box.add_widget(note); p=None
        def save():
            try: a=float(amount.text); assert a>0 and a<=balance
            except: return self.notice('Debt payment','Enter a positive amount not exceeding balance.')
            self.cur.execute('INSERT INTO debt_payments(day,amount,method,note,created_at) VALUES(?,?,?,?,?)',(today(),a,method.text,note.text,datetime.now().isoformat())); self.con.commit(); p.dismiss(); self.dashboard()
        p=self.popup('Collect debt',box,[('CANCEL',lambda:p.dismiss()),('SAVE',save)])
    def history_screen(self):
        rows=self.cur.execute('SELECT day,ps4,games,received FROM records WHERE COALESCE(voided,0)=0 ORDER BY id DESC LIMIT 30').fetchall()
        rows2=self.cur.execute('SELECT day,reason,amount FROM expenses WHERE COALESCE(voided,0)=0 ORDER BY id DESC LIMIT 30').fetchall()
        content=BoxLayout(orientation='vertical',spacing=dp(4)); content.add_widget(self.label('RECENT GAME INCOME',16,ACCENT))
        for r in rows: content.add_widget(self.label(f'{r[0]} | PS4 {r[1]} | {r[2]} games | {money(r[3])} Birr',12,MUTED,26))
        content.add_widget(self.label('RECENT EXPENSES',16,ACCENT))
        for r in rows2: content.add_widget(self.label(f'{r[0]} | {r[1]} | {money(r[2])} Birr',12,MUTED,26))
        self.popup('History',content,[('CLOSE',lambda:None)])
    def report_screen(self):
        income,expense=self.totals(today()); std=self.cur.execute('SELECT COALESCE(SUM(games),0) FROM records WHERE day=? AND COALESCE(voided,0)=0',(today(),)).fetchone()[0]; gta=self.cur.execute('SELECT COUNT(*) FROM gta_income WHERE day=? AND voided=0',(today(),)).fetchone()[0]
        content=BoxLayout(orientation='vertical',spacing=dp(8)); content.add_widget(self.label(f'DAILY REPORT • {today()}',18,ACCENT)); content.add_widget(self.label(f'Total income: {money(income)} Birr',16)); content.add_widget(self.label(f'Total expenses: {money(expense)} Birr',16)); content.add_widget(self.label(f'Net profit: {money(income-expense)} Birr',16)); content.add_widget(self.label(f'Standard games today: {std}   GTA sessions: {gta}',14,MUTED)); self.popup('Reports',content,[('CLOSE',lambda:None)])
    def period_report_screen(self):
        box=BoxLayout(orientation='vertical',spacing=dp(8))
        kind=Spinner(text='MONTHLY',values=['MONTHLY','YEARLY'],size_hint_y=None,height=dp(46))
        period=self.field('Period: YYYY-MM for month, YYYY for year')
        box.add_widget(kind); box.add_widget(period)
        p=None
        def show():
            value=period.text.strip()
            try:
                if kind.text=='MONTHLY':
                    datetime.strptime(value,'%Y-%m'); clause='substr(day,1,7)=?'
                else:
                    datetime.strptime(value,'%Y'); clause='substr(day,1,4)=?'
            except ValueError:
                return self.notice('Report','Use YYYY-MM for monthly or YYYY for yearly report.')
            args=(value,)
            a=self.cur.execute('SELECT COALESCE(SUM(received),0) FROM records WHERE COALESCE(voided,0)=0 AND '+clause,args).fetchone()[0]
            b=self.cur.execute('SELECT COALESCE(SUM(amount),0) FROM gta_income WHERE voided=0 AND '+clause,args).fetchone()[0]
            e=self.cur.execute('SELECT COALESCE(SUM(amount),0) FROM expenses WHERE COALESCE(voided,0)=0 AND '+clause,args).fetchone()[0]
            games=self.cur.execute('SELECT COALESCE(SUM(games),0) FROM records WHERE COALESCE(voided,0)=0 AND '+clause,args).fetchone()[0]
            income=float(a or 0)+float(b or 0); expense=float(e or 0)
            result=BoxLayout(orientation='vertical',spacing=dp(8))
            result.add_widget(self.label(f'{kind.text} REPORT • {value}',18,ACCENT))
            result.add_widget(self.label(f'Income: {money(income)} Birr',16))
            result.add_widget(self.label(f'Expenses: {money(expense)} Birr',16))
            result.add_widget(self.label(f'Net profit: {money(income-expense)} Birr',16,GREEN if income>=expense else RED))
            result.add_widget(self.label(f'Standard games: {games}',14,MUTED))
            p.dismiss(); self.popup('Period report',result,[('CLOSE',lambda:None)])
        p=self.popup('Monthly / yearly report',box,[('CANCEL',lambda:p.dismiss()),('SHOW REPORT',show)])

    def undo_last(self):
        if not self.last_action:
            return self.notice('Undo','No recent income action is available in this session.')
        table,rowid=self.last_action
        if table not in ('records','gta_income'):
            return self.notice('Undo','Only the most recent game income can be undone.')
        self.cur.execute(f'UPDATE {table} SET voided=1 WHERE id=?',(rowid,)); self.con.commit()
        self.last_action=None; self.notice('Undo','The most recent income entry was cancelled.'); self.dashboard()

    def shift_history(self):
        rows=self.cur.execute('SELECT day,employee,start_time,end_time,status FROM shifts ORDER BY id DESC LIMIT 30').fetchall(); content=BoxLayout(orientation='vertical',spacing=dp(4))
        for r in rows: content.add_widget(self.label(' | '.join(str(x or '-') for x in r),12,MUTED,42))
        self.popup('Employee / shift history',content,[('CLOSE',lambda:None)])
    def password_screen(self):
        box=BoxLayout(orientation='vertical',spacing=dp(7)); old=self.field('Current password (if set)',True); new=self.field('New password (minimum 4)',True); box.add_widget(old); box.add_widget(new); p=None
        def save():
            saved=self.setting('admin_password_hash')
            if saved and not hmac.compare_digest(self.hashpw(old.text),saved): return self.notice('Security','Current password is incorrect.')
            if len(new.text)<4: return self.notice('Security','Password must contain at least 4 characters.')
            self.set_setting('admin_password_hash',self.hashpw(new.text)); p.dismiss(); self.notice('Security','Admin password saved.')
        p=self.popup('Admin security',box,[('CANCEL',lambda:p.dismiss()),('SAVE',save)])
    def backup_info(self):
        self.notice('Database backup','The app database is stored in Android app-private storage. Use Android app backup / device transfer to preserve it. A dedicated export-to-file feature is planned.')

def sp(n):
    from kivy.metrics import sp as _sp
    return _sp(n)

if __name__=='__main__': AlphaApp().run()
