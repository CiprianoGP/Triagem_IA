-- Consultas úteis (abra no pgAdmin ou no psql, no banco "triagem").

-- 1. Chamados em aberto, na ordem de atendimento
SELECT id, empresa, area, urgencia, situacao, criado_em
  FROM chamado
 WHERE situacao IN ('na_fila', 'analisando', 'aguardando_revisao', 'falhou')
 ORDER BY CASE urgencia WHEN 'alta' THEN 1 WHEN 'media' THEN 2 WHEN 'baixa' THEN 3 ELSE 4 END, id;

-- 2. Quantos chamados por área e urgência
SELECT area, urgencia, count(*) AS total
  FROM chamado
 WHERE area IS NOT NULL
 GROUP BY area, urgencia
 ORDER BY total DESC, area;

-- 3. Quanto a pessoa manteve do que a IA sugeriu, por modelo
SELECT modelo_usado,
       count(*) AS revisados,
       round(100.0 * count(*) FILTER (WHERE area = area_ia) / count(*), 1)         AS area_mantida_pct,
       round(100.0 * count(*) FILTER (WHERE urgencia = urgencia_ia) / count(*), 1) AS urgencia_mantida_pct
  FROM chamado
 WHERE situacao = 'respondido' AND area_ia IS NOT NULL
 GROUP BY modelo_usado;

-- 4. Documentos mais citados: os manuais que mais resolvem
SELECT codigo, count(*) AS vezes_citado
  FROM chamado_fonte
 WHERE citada
 GROUP BY codigo
 ORDER BY vezes_citado DESC, codigo;

-- 5. Chamados que a base não soube responder: o que falta escrever no manual
SELECT c.id, c.area, c.texto, c.aviso
  FROM chamado c
 WHERE c.area_ia IS NOT NULL AND c.resposta_ia IS NULL
 ORDER BY c.id DESC;
