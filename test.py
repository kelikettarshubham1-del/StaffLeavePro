import mysql.connector
conn = mysql.connector.connect(host='localhost', user='root', password='root')
cur = conn.cursor()
cur.execute("CREATE DATABASE IF NOT EXISTS leave_system")
print("Database Created - leave_system")