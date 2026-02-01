# AgroAnalise MVP - Limitacoes Conhecidas

## Visao Geral

Este documento lista as limitacoes conhecidas da versao MVP do AgroAnalise, um software desktop para processamento de imagens de drone com geracao de mapas de indices de vegetacao.

## Limitacoes de Funcionalidade

### 1. Processamento ODM

- **Dependencia do Docker**: Requer Docker Desktop instalado e rodando. Nao funciona sem Docker.
- **Modo Offline**: O primeiro uso requer download da imagem Docker `opendronemap/odm` (~5GB).
- **Recursos de Hardware**: Processamento de grandes conjuntos de imagens (500+) pode exigir 16GB+ RAM.
- **Formatos Limitados**: Apenas imagens JPG, JPEG, TIFF e DNG sao suportadas.

### 2. Calculo de Indices

- **Banda NIR**: Indices NDVI, SAVI e GNDVI requerem banda NIR. Sem NIR, utiliza fallback ExG (RGB-only).
- **Otsu Segmentacao**: Em imagens muito uniformes, Otsu pode falhar e usar thresholds fixos.
- **Resolucao**: Indices herdados da resolucao do ortomosaico processado.

### 3. Interface Grafica

- **Tela Inicial**: A tela de projetos recentes (Home) nao foi implementada nesta versao.
- **Comparacao Temporal**: O dialogo de comparacao entre processamentos nao foi implementado.
- **Preview em Tempo Real**: Nao ha preview durante o processamento ODM.
- **Cancelamento**: Cancelar processamento pode demorar para liberar recursos Docker.

### 4. Exportacao

- **PDF**: Relatorio PDF nao inclui thumbnail do mapa (apenas texto/tabelas).
- **Shapefile**: Poligonos podem ser simplificados dependendo da resolucao do raster.
- **Nomes de Arquivos**: Caracteres especiais em nomes de projeto podem causar problemas.

## Cenarios Nao Cobertos por Testes

1. **Processamento real com Docker**: Testes usam mocks para Docker/ODM.
2. **Imagens com metadados GPS reais**: Testes usam imagens sinteticas sem EXIF GPS.
3. **Grandes volumes de dados**: Testes usam rasters pequenos (100x100 pixels).
4. **Plataformas Windows/macOS**: Testes executados apenas em Linux.
5. **Memoria insuficiente**: Comportamento em sistemas com pouca RAM nao testado.

## Comportamentos de Edge Cases

| Cenario | Comportamento |
|---------|---------------|
| Pasta vazia de imagens | Permite avancar mas processamento falhara |
| Todas imagens sem GPS | Alerta exibido, mas permite continuar |
| Disco cheio durante exportacao | Erro reportado, arquivos parciais podem existir |
| Docker para durante processamento | Status fica preso em "Processando", requer reinicio |
| Raster com apenas NoData | Indices retornam NaN, segmentacao falha |

## Melhorias para Versao Futura

### Alta Prioridade

1. Implementar tela inicial com lista de projetos recentes
2. Adicionar comparacao temporal entre processamentos
3. Melhorar tratamento de erros do Docker
4. Suporte a bandas NIR em cameras multiespectrais
5. Cache de thumbnails para performance

### Media Prioridade

1. Exportacao de relatorio PDF com mapas
2. Suporte a GCPs (Ground Control Points)
3. Processamento em lotes
4. Backup automatico de projetos
5. Integracao com servicos de nuvem

### Baixa Prioridade

1. Suporte a outros formatos de imagem (RAW)
2. Plugins para indices customizados
3. Internacionalizacao (outros idiomas)
4. Modo escuro na interface
5. Atalhos de teclado

## Versao do Documento

- **Versao MVP**: 1.0.0
- **Data**: 2026-02-01
- **Testes Passando**: 103
