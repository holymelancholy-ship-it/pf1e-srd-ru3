   import fs from 'fs/promises';
   import path from 'path';
   import * as cheerio from 'cheerio';

   // Пример использования: node scripts/fetch-translation.mjs "Alchemist" "advanced_players_guide/class/base/alchemist.json"
   const searchQuery = process.argv[2];
   const targetEngPath = process.argv[3];

   if (!searchQuery || !targetEngPath) {
     console.log('Использование: node scripts/fetch-translation.mjs "Название на английском" "путь/к/файлу.json"');
     console.log('Пример: node scripts/fetch-translation.mjs "Alchemist" "advanced_players_guide/class/base/alchemist.json"');
     process.exit(1);
   }

   async function fetchTranslation() {
     try {
       console.log(`🔍 Ищем на pathfinder.family: "${searchQuery}"...`);
       
       // 1. Ищем страницу через внутренний поиск pathfinder.family (или можно подставить прямой URL, если он известен)
       // Для простоты используем прямой поиск по URL, если вы его знаете, или парсим страницу поиска
       const searchUrl = `https://pathfinder.family/search/?q=${encodeURIComponent(searchQuery)}`;
       const response = await fetch(searchUrl);
       const html = await response.text();
       const $ = cheerio.load(html);

       // Находим первую ссылку в результатах поиска
       const firstResult = $('.search-results a').first();
       if (!firstResult.length) {
         console.log('❌ Ничего не найдено. Попробуйте уточнить название.');
         return;
       }

       const pageUrl = 'https://pathfinder.family' + firstResult.attr('href');
       console.log(`✅ Найдено: ${pageUrl}`);

       // 2. Загружаем саму страницу с правилом
       const pageResponse = await fetch(pageUrl);
       const pageHtml = await pageResponse.text();
       const $page = cheerio.load(pageHtml);

       // 3. Извлекаем основной контент (обычно он в .content или article)
       // На pathfinder.family основной текст часто лежит в div с классом 'content' или 'rule-content'
       const content = $page('.content, .rule-content, main').first().html();
       
       if (!content) {
         console.log('⚠️ Не удалось извлечь контент. Возможно, структура сайта изменилась.');
         return;
       }

       // 4. Формируем путь для RU файла
       const ruPath = targetEngPath.replace('ENG/', 'RU/');
       const fullPath = path.join('src/content', ruPath);

       // 5. Создаем структуру JSON
       const ruData = {
         name_ru: $page('h1').first().text().trim() || searchQuery,
         body_ru: content,
         // Остальные поля можно скопировать из ENG файла при желании
         translator: "pathfinder.family (auto-extracted)"
       };

       // 6. Создаем директории, если их нет
       await fs.mkdir(path.dirname(fullPath), { recursive: true });
       
       // 7. Записываем файл
       await fs.writeFile(fullPath, JSON.stringify(ruData, null, 2), 'utf-8');
       console.log(`💾 Успешно сохранено в: ${fullPath}`);

     } catch (error) {
       console.error('❌ Ошибка:', error.message);
     }
   }

   fetchTranslation();
   