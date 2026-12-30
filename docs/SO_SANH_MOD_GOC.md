# Structura khác gì 7 mod gốc của YUNG?

Structura có **33 ID công trình** trong 7 nhóm. Con số này gồm 13 biến thể hầm mỏ và 11 nhóm trang trí Extras. Điểm khác dễ thấy khi chơi là thiếu Spider Dungeon, đường hầm có bố cục khác và quái mạnh hơn theo mặc định.

Bản so sánh dựa trên mã Java của 7 commit trong [NOTICE](../NOTICE.txt), tài nguyên trong `upstream/` và mã tạo pack cho Java 26.2–26.4.1. Các liên kết ở cột đầu trỏ tới đúng phiên bản mã gốc. Số liệu bên dưới mô tả cấu hình sinh thế giới, chưa đo tần suất thực tế trong game.

## Theo từng mod

| Mod và số ID trong pack | Structura giữ lại | Khác biệt khi chơi |
| --- | --- | --- |
| [Better Dungeons][dungeons] · 4 | Small, Small Nether, Skeleton và Zombie Dungeon | Mod ghép Spider Dungeon bằng mã Java riêng. Bản port bỏ công trình này, bảng loot và điều kiện khám phá tương ứng trong thành tựu Professional Dungeoneer. |
| [Better Mineshafts][mines] · 13 | Các biến thể theo biome, vật liệu và quy tắc trang trí | Mod tự nối nhánh theo chiều dài và tỉ lệ từng loại phòng. Structura dùng jigsaw ghép 14 mẫu chung, đổi vật liệu theo biome. Cùng seed có thể cho đường đi và phòng cuối khác nhau. |
| [Better Desert Temples][desert] · 1 | Các phòng, khảo cổ và vùng tránh làng 6 chunk | Mod mặc định kiểm tra người chơi sinh tồn mỗi 100 tick để áp dụng Mining Fatigue III khi đền chưa được chinh phục. Pack thiếu cơ chế theo dõi này nên người chơi có thể đào xuyên đền dễ hơn. |
| [Better Jungle Temples][jungle] · 1 | Phòng, bẫy và khoảng tránh đền rừng vanilla 4 chunk | Pack loại các mảnh có điều kiện tích hợp Create, Supplementaries hoặc Alex’s Mobs. Mod dùng tag để mở rộng danh sách công trình cần tránh, pack chỉ tham chiếu một tập đền vanilla. |
| [Better Ocean Monuments][ocean] · 1 | Bản đồ thám hiểm, phòng và vùng sinh guardian | Phòng Parthenon có thể lặp vì trọng số không đảm bảo giới hạn một lần. Mod giữ đinh ba đặc biệt khỏi biến mất. Pack thêm Sharpness VII cho đinh ba trong mẫu nhưng vẫn áp dụng cơ chế biến mất của vanilla. |
| [Better Witch Huts][witch] · 2 | Witch Hut, Witch Circle và các tag sinh mèo đen | Mod kéo cột gỗ và hàng rào xuống theo địa hình. Pack chỉ thay khối đánh dấu chân cột nên có thể còn khoảng hở bên dưới. |
| [YUNG’s Extras][extras] · 11 | 62 mẫu sa mạc và đầm lầy | Pack gom các feature thành nhóm jigsaw, chọn một mẫu mỗi lần đặt và ước tính tần suất từ độ hiếm. Ví dụ, giếng dùng 9 mẫu với tần suất đặt thử 9/1200. Mod còn kiểm tra cát và khoảng trống dưới nền trước khi đặt giếng. |

Cả [đền sa mạc][desertplace] và [đền rừng][jungle] đều dò biome sông hoặc biển trong bán kính **48 block tại Y=120** để loại vị trí. Structura giữ thông số phân bố nhưng bỏ phép dò này, nên đền có thể xuất hiện gần bờ hơn.

Một số chi tiết như độ oxy hóa của đồng và cỏ biển được chọn lúc build rồi lưu vào mẫu NBT. Khi mẫu lặp lại, các chi tiết ấy cũng lặp lại. Những quy tắc dùng `minecraft:rule` vẫn có thể cho kết quả khác mỗi lần đặt. [Cách chuyển đổi](ARCHITECTURE.md)

## Chọn độ khó

Từ thư mục gốc, chọn một trong hai lệnh. Cả hai ghi đè `mydatapack.zip` khi build thành công.

| Lệnh | Nhóm guardian tại monument | Số quái mỗi lượt của spawner nhện hang trong phòng hầm mỏ | Thời gian chờ tối thiểu |
| --- | --- | --- | --- |
| `python3 tools/build.py` | 2–5 | 6 | 100 tick |
| `python3 tools/build.py --no-difficulty-boost` | 1–3 | 4 | 200 tick |

Tùy chọn mới bỏ bước [tăng độ khó](../tools/difficulty.py), gồm cả tăng máu và sát thương của các mob được hỗ trợ. Nó giữ các giá trị sau chuyển đổi. Những thay đổi riêng của từng mod như Sharpness VII trên đinh ba vẫn áp dụng. Số mob thực tế còn phụ thuộc điều kiện sinh và giới hạn quanh spawner.

## Datapack và plugin

- **Vanilla** dùng trực tiếp ZIP vừa build.
- **Paper/Folia** chạy tiếp `gradle -p paper build` với JDK 25 và Gradle 9 để nhúng ZIP vào JAR. Chọn độ khó lúc build. Trong [cấu hình plugin](../paper/src/main/resources/config.yml), bạn có thể bật/tắt từng nhóm hoặc ID rồi khởi động lại. Plugin dùng cùng dữ liệu với datapack nên các khác biệt trong bảng cũng áp dụng cho plugin.
- **Thế giới cũ** giữ các công trình đã sinh. Khi tắt một biến thể hầm mỏ, biome đó có thể thiếu hầm mỏ nếu biến thể khác vẫn thay thế cùng loại vanilla. Tắt cả nhóm để khôi phục hầm mỏ vanilla trong chunk mới. [Hướng dẫn Paper/Folia](../paper/README.md)

[dungeons]: https://github.com/YUNG-GANG/YUNGs-Better-Dungeons/blob/631719bfeca523773c01e10016b3361567c44a25/Common/src/main/java/com/yungnickyoung/minecraft/betterdungeons/world/structure/spider_dungeon/SpiderDungeonStructure.java
[mines]: https://github.com/YUNG-GANG/YUNGs-Better-Mineshafts/blob/89399904d42d059e31dd3e0bdf3ab7d3560fab8a/Common/src/main/java/com/yungnickyoung/minecraft/bettermineshafts/world/generator/BetterMineshaftGenerator.java
[desert]: https://github.com/YUNG-GANG/YUNGs-Better-Desert-Temples/blob/0b0f1e1c399dba1c9731946242f7e4ae9dec365a/Common/src/main/java/com/yungnickyoung/minecraft/betterdeserttemples/mixin/ServerPlayerTickMixin.java
[desertplace]: https://github.com/YUNG-GANG/YUNGs-Better-Desert-Temples/blob/0b0f1e1c399dba1c9731946242f7e4ae9dec365a/Common/src/main/java/com/yungnickyoung/minecraft/betterdeserttemples/world/placement/BetterDesertTemplePlacement.java
[jungle]: https://github.com/YUNG-GANG/YUNGs-Better-Jungle-Temples/blob/b4bd31d18ae8073221fdfddc29e1127372b12ac6/Common/src/main/java/com/yungnickyoung/minecraft/betterjungletemples/world/placement/BetterJungleTemplePlacement.java
[ocean]: https://github.com/YUNG-GANG/YUNGs-Better-Ocean-Monuments/blob/2174d15ed87ac9eb654dfd93dc3744d1288712df/Common/src/main/java/com/yungnickyoung/minecraft/betteroceanmonuments/mixin/PersistentTridentMixin.java
[witch]: https://github.com/YUNG-GANG/YUNGs-Better-Witch-Huts/blob/9dae4e7ab320c98fd5925d97e59b87c39f278483/Common/src/main/java/com/yungnickyoung/minecraft/betterwitchhuts/world/processor/LegProcessor.java
[extras]: https://github.com/YUNG-GANG/YUNGs-Extras/blob/33c1bde3dee72a310ca545544c1f0ce7aa48691f/Common/src/main/java/com/yungnickyoung/minecraft/yungsextras/world/feature/desert/DesertWellFeature.java
