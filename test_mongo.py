from pymongo import MongoClient

# 填入組員提供的連線字串
MONGO_URI = "mongodb+srv://Kuro:abc12345678@cluster0.n5hfjhx.mongodb.net/admin?retryWrites=true&w=majority"

try:
  # 建立連線
  client = MongoClient(MONGO_URI)

  # 測試連線是否成功（ping 指令）
  client.admin.command('ping')
  print('🎉 成功連線到 MongoDB Atlas！')

  # 檢查組員建立的資料庫名稱
  db = client['Schema']
  print('📦 資料庫裡的 Collection 有：', db.list_collection_names())

  # 測試讀取 inventory 裡的一筆資料
  sample_item = db.inventory.find_one()
  print('📄 成功讀取一筆庫存資料：', sample_item)

except Exception as e:
  print('❌ 連線失敗，錯誤原因是：', e)