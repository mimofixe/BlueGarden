"""Gerador do dataset de treino v2 (Milestone 3) para as categorias de texto.

Porquê um gerador e não só exemplos escritos à mão?
  As sementes (sementes.csv) eram poucas e muito repetitivas: os mesmos 6 nomes
  ("Ana Teste", "Joao Exemplo", ...) e frases quase iguais. O modelo aprendia o
  NOME do ficheiro e o "molde" das frases em vez do padrão geral de cada categoria.

Ideias usadas para o modelo aprender o padrão GERAL e não o nosso molde:
  1. Muitos SUBTIPOS por categoria (ex.: Documentos pessoais = CV, carta de
     condução, contrato de arrendamento, certidão de nascimento, ...). Na avaliação
     deixamos subtipos inteiros de fora (GroupKFold), por isso o modelo é testado em
     tipos de documento que NUNCA viu.
  2. Composição aleatória: cada exemplo junta um título (às vezes nenhum), um número
     variável de frases do subtipo, por ordem aleatória, e frases "neutras" comuns a
     todas as categorias (datas, moradas, emails, "Página 1 de 3"...).
  3. Exemplos difíceis de propósito (confundidores): exercícios de contabilidade com
     IVA (Académico), certificado de matrícula (Documentos pessoais), recibo de propinas
     (Faturas). Obrigam o modelo a olhar para o conjunto e não para uma palavra.
  4. Nomes de ficheiro genéricos em ~40% dos casos ("scan0003.pdf", "Documento1.docx",
     "download (2).pdf"), para o modelo não depender do nome.
  5. Ruído: erros de OCR, acentos perdidos, texto cortado, maiúsculas, mistura PT/EN.

O resultado é determinístico (semente aleatória fixa) e fica em dataset/gerado.csv.
Uso:  python dataset/gerar_dataset.py [--n 650] [--semente 2026]
"""
import argparse
import csv
import os
import random
import string

AQUI = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# Peças partilhadas (preenchem os {marcadores} das frases)
# --------------------------------------------------------------------------
PRIMEIROS = ["Sofia", "Tiago", "Beatriz", "Gonçalo", "Mariana", "Diogo", "Leonor", "Rafael",
             "Carolina", "Miguel", "Inês", "Tomás", "Matilde", "Duarte", "Francisca", "Afonso",
             "Joana", "Rodrigo", "Catarina", "André", "Helena", "Nuno", "Rita", "Bruno", "Marta",
             "Hugo", "Filipa", "Vasco", "Daniela", "Paulo", "Emma", "Liam", "Olivia", "Noah",
             "Chloé", "Lucas", "Amira", "Yuki", "Kwame", "Priya", "Mateus", "Larissa", "Igor"]
APELIDOS = ["Silva", "Santos", "Ferreira", "Pereira", "Oliveira", "Costa", "Rodrigues",
            "Martins", "Jesus", "Sousa", "Fernandes", "Gonçalves", "Gomes", "Lopes", "Marques",
            "Alves", "Almeida", "Ribeiro", "Pinto", "Carvalho", "Teixeira", "Moreira", "Correia",
            "Mendes", "Nunes", "Vieira", "Monteiro", "Cardoso", "Rocha", "Neves", "Brown",
            "Smith", "Müller", "Dubois", "Tanaka", "Mensah", "Patel", "Barbosa", "Azevedo"]
CIDADES = ["Lisboa", "Porto", "Sintra", "Coimbra", "Braga", "Faro", "Setúbal", "Aveiro",
           "Évora", "Leiria", "Cascais", "Amadora", "Almada", "Viseu", "Funchal", "Ponta Delgada",
           "Oeiras", "Loures", "Guimarães", "Odivelas"]
RUAS = ["Rua da Liberdade", "Avenida da República", "Rua Augusta", "Travessa do Carmo",
        "Rua Dr. António José de Almeida", "Avenida 25 de Abril", "Rua das Flores",
        "Largo do Município", "Estrada de Benfica", "Rua de Santa Catarina", "Rua do Sol"]
EMPRESAS = ["Tecnologias Atlântico, Lda.", "Mercado Central S.A.", "Rede Norte Comunicações",
            "Águas do Vale", "Energia Luz Mais", "Farmácia Sol Nascente", "Padaria Estrela",
            "Oficina Rápida Auto", "Livraria Página Seis", "Ginásio Forma Viva",
            "Seguradora Horizonte", "Banco Ponte Azul", "Restaurante O Cantinho",
            "Northwind Traders Ltd.", "Acme Online Store", "CloudBox Inc."]
UCS = ["Sistemas Distribuídos", "Inteligência Artificial", "Bases de Dados", "Cálculo II",
       "Física Aplicada", "Engenharia de Software", "Redes de Computadores", "Compiladores",
       "Sistemas Operativos", "Matemática Discreta", "Contabilidade Financeira",
       "Direito dos Contratos", "Microeconomia", "Psicologia Cognitiva", "Química Orgânica",
       "História Contemporânea", "Anatomia", "Estatística", "Marketing Digital",
       "Programação Orientada a Objetos", "Gestão de Projetos", "Sociologia",
       "Biologia Celular", "Termodinâmica", "Linguística", "Arquitetura de Computadores"]
UCS_EN = ["Machine Learning", "Organic Chemistry", "Linear Algebra", "Operating Systems",
          "Macroeconomics", "Software Engineering", "Cognitive Psychology", "Data Structures",
          "World History", "Thermodynamics", "Corporate Finance", "Computer Networks"]
ESCOLAS = ["Universidade Europeia", "Universidade de Lisboa", "Instituto Politécnico de Leiria",
           "Universidade do Porto", "Universidade Nova de Lisboa", "Universidade do Minho",
           "Universidade de Coimbra", "ISCTE", "Instituto Superior Técnico"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def nome_pessoa(r):
    return f"{r.choice(PRIMEIROS)} {r.choice(APELIDOS)}" + (f" {r.choice(APELIDOS)}" if r.random() < .4 else "")


def data(r):
    d, m, a = r.randint(1, 28), r.randint(1, 12), r.randint(2019, 2026)
    return r.choice([f"{d:02d}/{m:02d}/{a}", f"{a}-{m:02d}-{d:02d}", f"{d} de {MESES[m-1]} de {a}"])


def valor(r):
    v = r.choice([r.uniform(1, 60), r.uniform(20, 300), r.uniform(100, 2500)])
    return f"{v:.2f}".replace(".", ",") if r.random() < .75 else f"{v:.2f}"


def preencher(frase, r):
    reps = {
        "{nome}": lambda: nome_pessoa(r), "{data}": lambda: data(r), "{valor}": lambda: valor(r),
        "{nif}": lambda: str(r.randint(100000000, 299999999)),
        "{num}": lambda: str(r.randint(1, 99)), "{numg}": lambda: str(r.randint(1000, 999999)),
        "{ano}": lambda: str(r.randint(2019, 2026)), "{cidade}": lambda: r.choice(CIDADES),
        "{morada}": lambda: f"{r.choice(RUAS)}, n.º {r.randint(1, 250)}, {r.randint(1000, 9999)}-{r.randint(100, 999)} {r.choice(CIDADES)}",
        "{empresa}": lambda: r.choice(EMPRESAS), "{uc}": lambda: r.choice(UCS),
        "{uc_en}": lambda: r.choice(UCS_EN), "{escola}": lambda: r.choice(ESCOLAS),
        "{mes}": lambda: r.choice(MESES), "{pct}": lambda: str(r.choice([6, 13, 23])),
        "{iban}": lambda: "PT50 " + " ".join(str(r.randint(1000, 9999)) for _ in range(5)),
        "{email}": lambda: f"{r.choice(PRIMEIROS).lower()}.{r.choice(APELIDOS).lower()}@{r.choice(['gmail.com', 'outlook.pt', 'sapo.pt', 'edu.ulisboa.pt'])}",
        "{tel}": lambda: f"9{r.choice('1236')}{r.randint(1000000, 9999999)}",
    }
    for k, f in reps.items():
        while k in frase:
            frase = frase.replace(k, f(), 1)
    return frase


# Frases neutras: aparecem em QUALQUER categoria, para não servirem de pista
NEUTRAS = ["Página {num} de {num}", "{data}", "{cidade}, {data}", "Morada: {morada}",
           "Email: {email}", "Telefone: {tel}", "Contacto {tel}", "{nome}", "Nome: {nome}",
           "Ref. {numg}", "Documento n.º {numg}", "Data: {data}", "Observações:", "Anexo {num}",
           "Lisboa", "Assunto:", "Original", "Cópia", "Versão {num}", "Page {num} of {num}",
           "Date: {data}", "Name: {nome}", "N.º {numg}", "Obrigado", "Atenciosamente"]

# --------------------------------------------------------------------------
# Subtipos por categoria: (id, língua, títulos, frases, nomes de ficheiro)
# --------------------------------------------------------------------------
ACADEMICO = [
    ("slides_aula", "pt", ["Aula {num} – {uc}", "{uc} · Semana {num}", "{escola} | {uc}"],
     ["Sumário da aula", "Objetivos de aprendizagem", "Revisão da aula anterior", "Leitura recomendada: capítulo {num}",
      "Exemplo prático", "Questões para discussão", "Próxima aula: continuação do tema", "Docente: Prof. {nome}",
      "Conceitos fundamentais", "Definição", "Diapositivo {num}", "Fonte: manual adotado na unidade curricular",
      "Resumo dos pontos principais", "Para a próxima semana ler os slides"],
     ["slides_aula{num}", "{uc}_semana{num}", "aula_{num}_teorica", "T{num}_{uc}", "apresentacao_aula"]),
    ("enunciado_trabalho", "pt", ["Enunciado do Trabalho Prático {num}", "Projeto de {uc}", "Trabalho de Grupo – {uc}"],
     ["Os grupos devem ter no máximo {num} elementos", "Data limite de entrega: {data}", "Critérios de avaliação",
      "A entrega é feita através da plataforma Moodle", "O relatório não deve exceder {num} páginas",
      "Plágio implica a anulação do trabalho", "Ponderação na nota final: {num}%", "Defesa oral obrigatória",
      "Objetivos do trabalho", "Requisitos mínimos", "Bom trabalho!", "Licenciatura em {uc}",
      "Dúvidas devem ser colocadas no fórum da unidade curricular"],
     ["enunciado_TP{num}", "enunciado_projeto", "trabalho_pratico_{num}", "{uc}_enunciado", "projeto_{ano}"]),
    ("exame", "pt", ["Exame de {uc} – Época Normal", "Teste Intercalar de {uc}", "Frequência {num}"],
     ["Duração: {num}0 minutos", "Não é permitida a consulta de elementos", "Grupo I", "Grupo II",
      "Responda justificando todas as respostas", "Cotação: {num} valores", "Pergunta {num}",
      "Número de aluno: ________", "Bom trabalho", "Leia atentamente o enunciado",
      "Assinale a opção correta", "Época de recurso", "Prova escrita individual"],
     ["exame_{uc}", "teste_{num}", "frequencia_{ano}", "exame_recurso", "teste_intercalar"]),
    ("resolucao", "pt", ["Resolução da Ficha {num}", "Correção do Teste – {uc}", "Proposta de resolução"],
     ["Resolução do exercício {num}", "Logo, conclui-se que", "Substituindo na equação", "Tem-se então",
      "Nota: este passo é frequentemente esquecido", "A resposta correta é a alínea b)",
      "Critérios de correção", "Demonstração:", "Portanto o resultado é {num}", "Q.E.D."],
     ["resolucao_ficha{num}", "correcao_teste", "solucoes_{uc}", "resolucao_exame_{ano}"]),
    ("ficha_exercicios", "pt", ["Ficha de Exercícios n.º {num}", "{uc} – Exercícios", "Caderno de exercícios"],
     ["Exercício {num}", "Considere a função", "Calcule", "Determine o valor de", "Mostre que",
      "Justifique a sua resposta", "Resolva o sistema de equações", "Esboce o gráfico",
      "Exercícios propostos para as aulas práticas", "Alínea a)", "Alínea b)", "Sugestão: use o teorema"],
     ["ficha{num}", "exercicios_{uc}", "ficha_pratica_{num}", "TP{num}_exercicios"]),
    ("apontamentos", "pt", ["Apontamentos de {uc}", "Resumos para o exame", "Notas da aula"],
     ["matéria para o teste", "importante!!", "o professor disse que sai no exame", "rever capítulo {num}",
      "definição a decorar", "ver slides da aula {num}", "exemplo dado na aula", "fórmulas principais",
      "não esquecer", "resumo do capítulo {num}", "dúvida: perguntar na próxima aula", "estudar até sexta"],
     ["apontamentos_{uc}", "resumo_{uc}", "notas_aula", "resumos_exame", "cabula_{uc}"]),
    ("relatorio", "pt", ["Relatório – {uc}", "Relatório do Trabalho Prático {num}", "Relatório de Projeto"],
     ["Introdução", "Metodologia", "Resultados e discussão", "Conclusão", "Referências bibliográficas",
      "Índice", "Lista de figuras", "Trabalho realizado por {nome}, aluno n.º {numg}", "Trabalho futuro",
      "Neste relatório apresenta-se", "Figura {num}: arquitetura proposta", "Tabela {num}: resultados obtidos",
      "Docente: {nome}", "Ano letivo {ano}/{ano}"],
     ["relatorio_final", "relatorio_TP{num}", "relatorio_{uc}", "relatorio_grupo{num}", "Relatorio v{num}"]),
    ("relatorio_lab", "pt", ["Relatório de Laboratório", "Atividade Laboratorial {num}", "Protocolo experimental"],
     ["Material utilizado", "Procedimento experimental", "Registo de observações", "Tratamento de dados",
      "Erro relativo", "Montagem experimental", "Incerteza da medição", "Gráfico {num}", "Turno prático {num}",
      "Análise dos resultados obtidos"],
     ["relatorio_lab{num}", "AL{num}", "laboratorio_{uc}", "protocolo_{num}"]),
    ("dissertacao", "pt", ["Dissertação de Mestrado", "Tese de Doutoramento", "Projeto Final de Licenciatura"],
     ["Resumo", "Palavras-chave", "Agradecimentos", "Estado da arte", "Orientador: Prof. Doutor {nome}",
      "Capítulo {num}", "Trabalho relacionado", "Hipótese de investigação", "Revisão da literatura",
      "Dissertação apresentada para obtenção do grau de Mestre", "Abstract", "Bibliografia"],
     ["dissertacao_final", "tese_v{num}", "PFL_{ano}", "capitulo{num}", "estado_da_arte"]),
    ("programa_uc", "pt", ["Ficha da Unidade Curricular", "Programa de {uc}", "Guia da UC"],
     ["ECTS: {num}", "Conteúdos programáticos", "Metodologias de ensino", "Avaliação contínua",
      "Bibliografia principal", "Horas de contacto", "Pré-requisitos", "Resultados de aprendizagem",
      "Regente: {nome}", "Semestre {num}", "Avaliação por exame final"],
     ["programa_{uc}", "ficha_uc", "FUC_{uc}", "guia_uc_{ano}"]),
    ("pauta_horario", "pt", ["Pauta de Avaliação", "Horário do {num}.º semestre", "Calendário de avaliações"],
     ["Número", "Nota final", "Aprovado", "Reprovado", "Turma {num}", "Sala {num}.{num}", "Segunda-feira",
      "Época normal", "Revisão de provas", "Turno T{num}", "Calendário escolar {ano}/{ano}", "Aulas teóricas"],
     ["pauta_{uc}", "horario_semestre", "calendario_avaliacoes", "notas_finais", "pauta_final"]),
    ("contabilidade_exercicio", "pt", ["Contabilidade Financeira – Caso Prático {num}", "Exercício de Fiscalidade"],
     ["A empresa emitiu uma fatura com IVA à taxa de {pct}%", "Proceda ao lançamento contabilístico",
      "Elabore o balanço e a demonstração de resultados", "Calcule o IVA a entregar ao Estado",
      "Débito e crédito das contas", "Exercício para a aula prática", "Classe 2 – Terceiros",
      "Resolução na próxima aula", "Considere os seguintes movimentos do mês"],
     ["caso_pratico{num}", "exercicios_contabilidade", "fiscalidade_ficha{num}", "CF_aula{num}"]),
    ("direito_trabalho_academico", "pt", ["Direito dos Contratos – Hipótese Prática", "Comentário de jurisprudência"],
     ["Analise a validade do contrato à luz do Código Civil", "Hipótese prática n.º {num}",
      "Identifique as partes e os vícios da vontade", "Doutrina e jurisprudência", "Artigo {num}.º do Código Civil",
      "Resolva a hipótese fundamentando juridicamente", "Aula prática de Direito", "Frequência de Direito"],
     ["hipotese_pratica{num}", "direito_contratos", "comentario_acordao", "casos_praticos_direito"]),
    ("lecture_notes_en", "en", ["Lecture {num}: {uc_en}", "{uc_en} – Week {num}", "Course notes"],
     ["Learning outcomes", "Recap of last lecture", "Reading: chapter {num}", "Example", "Theorem {num}",
      "Proof", "Exercises for the tutorial", "Key concepts", "Further reading", "Instructor: Dr. {nome}",
      "Midterm review", "See the textbook for details"],
     ["lecture{num}", "week{num}_notes", "{uc_en}_notes", "lec{num}_slides", "course_notes"]),
    ("assignment_en", "en", ["Assignment {num}", "Homework {num} – {uc_en}", "Problem Set {num}"],
     ["Due date: {data}", "Submit via the course website", "Late submissions lose {num}% per day",
      "Show all your work", "Problem {num}", "Collaboration policy", "Grading rubric", "Total: 100 points",
      "Write your student ID on the first page", "Office hours"],
     ["hw{num}", "assignment{num}", "problem_set_{num}", "homework_{uc_en}"]),
    ("paper_en", "en", ["{uc_en}: a survey", "On the analysis of", "An empirical study"],
     ["Abstract", "Keywords", "Introduction", "Related work", "Experimental results", "Conclusion",
      "References", "In this paper we propose", "Our method outperforms the baseline",
      "Department of Computer Science", "Acknowledgements", "Dataset and evaluation"],
     ["paper_draft", "artigo_{ano}", "survey_{uc_en}", "manuscript_v{num}", "preprint"]),
    ("exam_en", "en", ["Final Exam – {uc_en}", "Midterm Examination", "Quiz {num}"],
     ["Time allowed: {num}0 minutes", "Answer all questions", "Closed book", "Question {num}",
      "Marks: {num}", "Student number", "Section A", "Section B", "Calculators are permitted", "Good luck"],
     ["final_exam", "midterm_{ano}", "quiz{num}", "exam_{uc_en}"]),
]

PESSOAIS = [
    ("cv", "pt", ["Curriculum Vitae", "CV – {nome}", "Currículo"],
     ["Experiência profissional", "Formação académica", "Competências linguísticas", "Competências digitais",
      "Dados pessoais", "Data de nascimento: {data}", "Nacionalidade: Portuguesa", "Carta de condução: categoria B",
      "Voluntariado", "Interesses", "Estágio em {empresa}", "Referências disponíveis mediante pedido",
      "Licenciatura em curso na {escola}", "Inglês: C1", "Perfil profissional"],
     ["CV_{nome}", "curriculo", "CV_{ano}", "curriculum_vitae", "CV_atualizado"]),
    ("resume_en", "en", ["Resume", "{nome} – Résumé", "Curriculum Vitae"],
     ["Work experience", "Education", "Skills", "Languages", "Professional summary", "References available upon request",
      "Contact", "Volunteer experience", "Certifications", "Internship at {empresa}", "LinkedIn profile"],
     ["resume", "resume_{nome}", "CV_english", "resume_{ano}"]),
    ("carta_motivacao", "pt", ["Carta de Motivação", "Candidatura espontânea", "Exmos. Senhores,"],
     ["Venho por este meio apresentar a minha candidatura", "Com os melhores cumprimentos",
      "Considero que o meu perfil se adequa", "Fico ao dispor para uma entrevista", "Junto envio o meu currículo",
      "Tenho particular interesse na vossa empresa", "Agradeço desde já a atenção dispensada",
      "Sem outro assunto de momento"],
     ["carta_motivacao", "carta_candidatura", "motivacao_{empresa}", "carta"]),
    ("cover_letter_en", "en", ["Cover Letter", "Dear Hiring Manager,", "Application for the position"],
     ["I am writing to apply for", "I would welcome the opportunity", "Thank you for your consideration",
      "Sincerely", "Please find my resume attached", "I believe my experience makes me", "Kind regards",
      "I look forward to hearing from you"],
     ["cover_letter", "coverletter_{empresa}", "application_letter"]),
    ("contrato_arrendamento", "pt", ["Contrato de Arrendamento Urbano para Habitação", "Contrato de Arrendamento"],
     ["Primeiro outorgante (senhorio)", "Segundo outorgante (arrendatário)", "Cláusula {num}.ª",
      "O prazo do contrato é de {num} anos", "A renda mensal é de {valor} euros", "Caução", "Fração autónoma",
      "Licença de utilização", "Feito em duplicado", "As partes declaram aceitar", "Denúncia do contrato",
      "Assinaturas dos outorgantes"],
     ["contrato_arrendamento", "contrato_casa", "arrendamento_{ano}", "contrato_renda"]),
    ("lease_en", "en", ["Residential Lease Agreement", "Tenancy Agreement"],
     ["Landlord", "Tenant", "Security deposit", "Term of the lease", "Monthly rent", "Signed by both parties",
      "The premises located at", "Termination"],
     ["lease_agreement", "tenancy_{ano}", "lease"]),
    ("contrato_trabalho", "pt", ["Contrato de Trabalho a Termo Certo", "Contrato Individual de Trabalho"],
     ["Entidade empregadora", "Trabalhador", "Período experimental de {num} dias", "Categoria profissional",
      "Local de trabalho", "Horário de trabalho", "Retribuição base mensal", "Cláusula {num}.ª",
      "Código do Trabalho", "Assinaturas", "Data de início: {data}"],
     ["contrato_trabalho", "contrato_{empresa}", "contrato_estagio", "contrato_assinado"]),
    ("certidao_nascimento", "pt", ["Certidão de Nascimento", "Assento de Nascimento"],
     ["Conservatória do Registo Civil de {cidade}", "Filho(a) de", "Pai:", "Mãe:", "Freguesia de",
      "Concelho de", "Naturalidade", "Averbamentos", "Código de acesso à certidão permanente",
      "Conservador(a)", "República Portuguesa"],
     ["certidao_nascimento", "certidao", "registo_nascimento"]),
    ("identificacao", "pt", ["Cartão de Cidadão", "Passaporte", "Título de Residência", "Carta de Condução"],
     ["República Portuguesa", "Apelido(s)", "Nome(s) próprio(s)", "Data de validade: {data}", "Sexo",
      "Altura", "Nacionalidade", "N.º de documento", "Data de emissão", "Assinatura do titular",
      "Categorias B", "Entidade emissora", "Instituto da Mobilidade e dos Transportes"],
     ["CC_frente_verso", "cartao_cidadao", "passaporte", "carta_conducao", "documento_identificacao"]),
    ("atestado_declaracao", "pt", ["Atestado de Residência", "Declaração", "Declaração sob Compromisso de Honra"],
     ["Junta de Freguesia de", "Atesta-se que reside na morada", "Para os devidos efeitos",
      "Eu, abaixo assinado(a), declaro", "Por ser verdade, vai assinar", "O(A) Presidente da Junta",
      "Selo branco", "Declaro sob compromisso de honra", "Portador do cartão de cidadão n.º {numg}"],
     ["atestado_residencia", "declaracao_honra", "declaracao", "atestado"]),
    ("procuracao_requerimento", "pt", ["Procuração", "Requerimento", "Exmo. Senhor Presidente"],
     ["Constitui seu bastante procurador", "A quem confere os poderes necessários", "Pede deferimento",
      "Vem requerer a V. Ex.ª", "Residente em {morada}", "Contribuinte n.º {nif}", "Assinatura reconhecida",
      "Câmara Municipal de {cidade}"],
     ["procuracao", "requerimento", "pedido_camara", "requerimento_{ano}"]),
    ("certificado_formacao", "pt", ["Certificado de Formação Profissional", "Certificado de Participação", "Diploma"],
     ["Certifica-se que", "Concluiu com aproveitamento", "Com a duração de {num} horas",
      "Classificação final: {num} valores", "Entidade formadora certificada pela DGERT", "Data de emissão: {data}",
      "Ação de formação", "O formador"],
     ["certificado_{num}", "certificado_formacao", "diploma_curso", "certificado_participacao"]),
    ("certificado_matricula_diploma", "pt", ["Certificado de Matrícula", "Diploma de Licenciatura", "Certidão de Conclusão de Curso"],
     ["Declara-se, para os devidos efeitos", "Se encontra matriculado(a) no ano letivo {ano}/{ano}",
      "Serviços Académicos da {escola}", "Concluiu o curso com média final de {num} valores",
      "Número de estudante {numg}", "Este documento é válido sem assinatura", "Grau de Licenciado"],
     ["certificado_matricula", "declaracao_matricula", "diploma_licenciatura", "certidao_conclusao"]),
    ("saude_pessoal", "pt", ["Declaração Médica", "Boletim de Vacinas", "Relatório Médico"],
     ["Utente n.º {numg}", "Centro de Saúde de {cidade}", "Médico de família", "Vacina administrada",
      "Declara-se que esteve em consulta", "Número de utente do SNS", "Data da consulta: {data}",
      "Carimbo e assinatura do médico", "Prescrição de óculos"],
     ["declaracao_medica", "boletim_vacinas", "relatorio_medico", "atestado_medico"]),
    ("apolice_seguro", "pt", ["Apólice de Seguro", "Condições Particulares"],
     ["Tomador do seguro", "Pessoa segura", "Coberturas", "Capital seguro", "Condições gerais",
      "Início da apólice: {data}", "Beneficiários", "Franquia", "Seguro de saúde", "Seguro automóvel"],
     ["apolice", "seguro_{ano}", "condicoes_particulares", "seguro_carro"]),
    ("carta_recomendacao", "pt", ["Carta de Recomendação", "Letter of Recommendation"],
     ["Tenho o prazer de recomendar", "Conheço o(a) candidato(a) há {num} anos", "Demonstrou grande empenho",
      "Recomendo sem reservas", "To whom it may concern", "I strongly recommend", "Fico disponível para esclarecimentos"],
     ["carta_recomendacao", "recomendacao", "reference_letter"]),
    ("registo_criminal_pessoal", "pt", ["Certificado de Registo Criminal", "Certificado de Residência Fiscal"],
     ["Finalidade do certificado", "Nada consta", "Pedido efetuado online", "Válido por {num} meses",
      "Identificação civil", "Direção-Geral da Administração da Justiça", "Código de validação"],
     ["registo_criminal", "certificado_registo", "certificado_residencia"]),
    ("birth_id_en", "en", ["Birth Certificate", "Passport", "Driving Licence"],
     ["Date of birth", "Place of birth", "Surname", "Given names", "Date of expiry", "Nationality",
      "Signature of holder", "Issuing authority", "Mother's name", "Father's name"],
     ["birth_certificate", "passport_scan", "driving_licence"]),
]

FATURAS = [
    ("fatura_energia_agua", "pt", ["Fatura de Eletricidade", "Fatura da Água", "Fatura Gás Natural"],
     ["Período de faturação: {data} a {data}", "Consumo em kWh", "Potência contratada", "Leitura real",
      "Total a pagar: {valor} €", "Data limite de pagamento: {data}", "IVA {pct}%", "Débito direto",
      "Entidade {numg} Referência {numg}", "NIF {nif}", "Taxa de exploração", "Contribuição audiovisual",
      "Consumo de água m3", "Tarifa de saneamento"],
     ["fatura_{empresa}", "fatura_luz_{mes}", "agua_{mes}", "fatura_eletricidade", "FT_{numg}"]),
    ("fatura_telecom", "pt", ["Fatura Telecomunicações", "Resumo da sua conta"],
     ["Mensalidade do pacote", "Chamadas e SMS", "Dados móveis", "Valor total {valor} €", "Período de {data} a {data}",
      "Fatura n.º FT {ano}/{numg}", "Débito na conta", "IVA à taxa normal", "N.º de cliente {numg}", "Fidelização"],
     ["fatura_telemovel", "fatura_internet_{mes}", "conta_{mes}", "fatura_net"]),
    ("talao_compras", "pt", ["Fatura Simplificada", "Talão de Compra", "Fatura-Recibo"],
     ["Contribuinte n.º {nif}", "Qtd.", "Preço unit.", "Total {valor} EUR", "IVA incluído", "Pagamento com cartão",
      "Troco 0,00", "Obrigado pela sua preferência", "ATCUD:", "Processado por programa certificado n.º {num}/AT",
      "Desconto cartão cliente", "Subtotal"],
     ["talao_{empresa}", "recibo_compras", "fatura_simplificada", "talao_{data}", "compras_{mes}"]),
    ("recibo_renda", "pt", ["Recibo de Renda Eletrónico", "Recibo de Quitação"],
     ["Recebi a quantia de {valor} €", "Referente à renda do mês de {mes}", "Locador", "Locatário",
      "Portal das Finanças", "Retenção na fonte", "Recibo n.º {num}", "Imóvel arrendado"],
     ["recibo_renda_{mes}", "recibo_renda", "renda_{mes}_{ano}"]),
    ("recibo_vencimento", "pt", ["Recibo de Vencimento", "Processamento Salarial"],
     ["Vencimento base", "Subsídio de alimentação", "Retenção IRS", "Segurança Social 11%", "Líquido a receber {valor} €",
      "Período: {mes} {ano}", "Remunerações", "Descontos", "N.º Segurança Social {numg}", "Horas extra"],
     ["recibo_vencimento_{mes}", "salario_{mes}", "payslip_{mes}", "recibo_ordenado"]),
    ("extrato_bancario", "pt", ["Extrato de Conta", "Extrato Bancário Mensal", "Movimentos da conta"],
     ["Saldo inicial", "Saldo final", "Saldo disponível {valor} €", "Débito", "Crédito", "Transferência MB WAY",
      "Compra com cartão", "Levantamento ATM", "IBAN {iban}", "Data valor", "Comissão de manutenção",
      "Conta à ordem n.º {numg}"],
     ["extrato_{mes}", "extrato_conta_{ano}", "movimentos_{mes}", "extrato_bancario"]),
    ("irs_impostos", "pt", ["Declaração Modelo 3 de IRS", "Nota de Liquidação", "Documento de Cobrança IUC"],
     ["Autoridade Tributária e Aduaneira", "Sujeito passivo", "Rendimentos da categoria A", "Reembolso de {valor} €",
      "Coleta líquida", "Deduções à coleta", "Imposto Único de Circulação", "IMI – prestação {num}",
      "Pagar até {data}", "Ano dos rendimentos: {ano}", "Agregado familiar"],
     ["IRS_{ano}", "nota_liquidacao", "IUC_{ano}", "IMI_{ano}", "comprovativo_irs"]),
    ("transferencia_pagamento", "pt", ["Comprovativo de Transferência", "Comprovativo de Pagamento"],
     ["Ordenante", "Beneficiário", "IBAN destino {iban}", "Montante {valor} EUR", "Descritivo",
      "Data do movimento {data}", "Pagamento de serviços", "Entidade {numg}", "Operação efetuada com sucesso",
      "Referência da operação"],
     ["comprovativo_transferencia", "comprovativo_pagamento", "talao_mb", "pagamento_{mes}"]),
    ("credito_emprestimo", "pt", ["Simulação de Crédito", "Plano de Pagamentos", "Contrato de Crédito ao Consumo"],
     ["Montante financiado {valor} €", "TAEG", "TAN", "Prestação mensal {valor} €", "Prazo {num}0 meses",
      "Euribor a 6 meses", "Spread", "Mapa de amortização", "Juros", "Capital em dívida"],
     ["simulacao_credito", "plano_pagamentos", "credito_habitacao", "emprestimo"]),
    ("orcamento_pessoal", "pt", ["Orçamento Mensal", "Controlo de Despesas", "Despesas da casa"],
     ["Renda;{valor}", "Supermercado;{valor}", "Passe;{valor}", "Ginásio;{valor}", "Total despesas {valor}",
      "Poupança do mês", "Saldo do mês", "Rendimentos", "Gastos fixos", "Gastos variáveis", "Contas a pagar"],
     ["orcamento_{ano}", "despesas_{mes}", "contas_casa", "budget", "gastos"]),
    ("propinas_recibo", "pt", ["Recibo de Propinas", "Documento de Pagamento – Serviços Académicos"],
     ["Pagamento da prestação {num} da propina", "Valor pago: {valor} €", "Serviços Financeiros da {escola}",
      "Referência Multibanco", "Recibo n.º {numg}", "NIF {nif}", "Isento de IVA ao abrigo do artigo 9.º",
      "Data de pagamento: {data}"],
     ["recibo_propina_{num}", "propinas_{ano}", "pagamento_propinas", "recibo_universidade"]),
    ("fatura_saude_servicos", "pt", ["Fatura Farmácia", "Fatura Consulta", "Fatura Oficina"],
     ["Comparticipação", "Valor do utente {valor} €", "NIF do adquirente {nif}", "Taxa moderadora", "Mão de obra",
      "Peças substituídas", "Total com IVA {valor} €", "Fatura n.º FR {numg}", "Isento de IVA"],
     ["fatura_farmacia", "fatura_consulta", "fatura_oficina", "fatura_dentista"]),
    ("aviso_cobranca", "pt", ["Aviso de Cobrança", "Nota de Crédito", "Aviso de Pagamento"],
     ["Prémio a pagar {valor} €", "Data limite {data}", "Nota de crédito referente à fatura", "Valor a devolver",
      "Em caso de atraso serão cobrados juros de mora", "Dados para pagamento", "Montante em dívida"],
     ["aviso_cobranca", "nota_credito", "aviso_pagamento", "premio_seguro"]),
    ("invoice_en", "en", ["Invoice", "Tax Invoice", "Order Confirmation"],
     ["Invoice number {numg}", "Bill to", "Subtotal", "VAT {pct}%", "Amount due {valor}", "Payment terms 30 days",
      "Order total", "Shipping", "Unit price", "Qty", "Thank you for your order", "Billing address"],
     ["invoice_{numg}", "invoice", "order_{numg}", "INV-{numg}"]),
    ("receipt_en", "en", ["Receipt", "Payment Receipt", "Your trip receipt"],
     ["Total charged {valor}", "Paid with Visa", "Subscription renewal", "Thanks for riding", "Tax", "Tip",
      "Billing period", "Transaction ID {numg}", "Your monthly plan"],
     ["receipt", "receipt_{mes}", "payment_receipt", "trip_receipt"]),
    ("bank_statement_en", "en", ["Account Statement", "Bank Statement", "Payslip"],
     ["Opening balance", "Closing balance", "Withdrawals", "Deposits", "Card payment", "Direct debit",
      "Gross pay", "Net pay {valor}", "Income tax", "Pay period"],
     ["statement_{mes}", "bank_statement", "payslip_{mes}"]),
]

CATEGORIAS = {"Académico": ACADEMICO, "Documentos pessoais": PESSOAIS, "Faturas e finanças": FATURAS}

# --------------------------------------------------------------------------
# Nomes de ficheiro
# --------------------------------------------------------------------------
GENERICOS = ["documento", "Documento{num}", "scan", "scan{numg}", "Scan_{ano}{num}", "digitalizar{numg}",
             "download", "download ({num})", "file", "ficheiro", "doc{num}", "CamScanner {num}-{num}-{ano}",
             "WhatsApp Document {ano}", "Novo Documento do Microsoft Word", "untitled", "sem título",
             "imprimir", "anexo", "attachment", "print_{numg}", "{hash}", "IMG_{numg}_scan", "Doc{numg}",
             "temp", "copia", "novo", "documento ({num})", "{ano}{numg}"]
EXTENSOES = [".pdf"] * 6 + [".docx"] * 3 + [".txt", ".md"]


def nome_ficheiro(r, nomes_subtipo, cat, sub_id):
    ext = r.choice(EXTENSOES)
    if sub_id == "orcamento_pessoal" and r.random() < .6:
        ext = ".csv"
    if r.random() < .4:  # nome genérico, sem pistas
        base = r.choice(GENERICOS)
        base = base.replace("{hash}", "".join(r.choice(string.hexdigits.lower()) for _ in range(12)))
    else:
        base = r.choice(nomes_subtipo)
        if r.random() < .3:
            base += r.choice(["_final", "_v2", " (1)", "_assinado", "_copia", "-{ano}", "_{num}", " FINAL"])
    base = preencher(base, r).replace("ç", "c") if r.random() < .3 else preencher(base, r)
    if r.random() < .5:
        base = base.replace(" ", "_")
    return base + ext


# --------------------------------------------------------------------------
# Ruído
# --------------------------------------------------------------------------
TROCAS_OCR = {"m": "rn", "l": "1", "o": "0", "e": "c", "a": "o", "i": "l", "ç": "c", "ã": "a", "é": "e"}


def ruido_ocr(texto, r, taxa):
    out = []
    for ch in texto:
        if ch.lower() in TROCAS_OCR and r.random() < taxa:
            out.append(TROCAS_OCR[ch.lower()])
        else:
            out.append(ch)
    t = "".join(out)
    if r.random() < .3:  # palavras coladas
        t = t.replace(" ", "", r.randint(1, 4))
    return t


def gerar_exemplo(r, cat, sub):
    sub_id, lingua, titulos, frases, nomes = sub
    partes = []
    if r.random() < .75:
        partes.append(preencher(r.choice(titulos), r))
    k = r.randint(2, min(len(frases), 10))
    partes += [preencher(f, r) for f in r.sample(frases, k)]
    partes += [preencher(r.choice(NEUTRAS), r) for _ in range(r.randint(0, 4))]
    if r.random() < .5:  # mais ordem aleatória, menos "molde"
        r.shuffle(partes)
    texto = (". " if r.random() < .5 else " ").join(partes)
    if r.random() < .15:
        texto = texto.upper()
    if r.random() < .25:
        texto = ruido_ocr(texto, r, r.uniform(.02, .08))
    if r.random() < .2:  # documento cortado (ex.: só a 1.ª página extraída)
        palavras = texto.split()
        texto = " ".join(palavras[: max(4, len(palavras) // 2)])
    if r.random() < .05:  # PDF digitalizado sem OCR: só o nome ajuda
        texto = ""
    return nome_ficheiro(r, nomes, cat, sub_id), texto


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=650, help="exemplos por categoria")
    p.add_argument("--semente", type=int, default=2026)
    p.add_argument("--saida", default=os.path.join(AQUI, "gerado.csv"))
    a = p.parse_args()
    r = random.Random(a.semente)
    linhas = []
    for cat, subtipos in CATEGORIAS.items():
        for i in range(a.n):
            sub = subtipos[i % len(subtipos)]  # subtipos equilibrados
            nome, texto = gerar_exemplo(r, cat, sub)
            linhas.append({"categoria": cat, "subtipo": sub[0], "nome": nome, "texto": texto})
    with open(a.saida, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["categoria", "subtipo", "nome", "texto"], delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    print(f"{len(linhas)} exemplos gravados em {a.saida}")


if __name__ == "__main__":
    main()
